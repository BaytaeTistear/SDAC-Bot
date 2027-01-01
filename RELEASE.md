# Sana-Chan Version 4.10.12 Experimental

Version 4.10.12 helps Sana answer role panel clicks in time.

- **Slow jobs no longer hold Sana up.** The daily backup, the restore tests and the storage check now run in the background, so Sana can keep answering while they work.
- **Role panels answer first.** Sana replies to the click before looking anything up in the database.
- **A late click changes nothing.** If Discord has already given up on a click, the member's roles stay as they were and the log gets one short line instead of a long error.

# Sana-Chan Version 4.10.11 Experimental

Version 4.10.11 makes emojis optional on reaction role panels.

- **No emoji needed for buttons and dropdowns.** Pick the role and post the panel. You can still add an emoji to any choice you like.
- **Remove an emoji you picked.** Open the emoji list again and choose Remove this emoji.
- **Emoji reactions still need one per choice**, because members react with it. The page now says so before you post, so you don't lose what you filled in.

# Sana-Chan Version 4.10.10 Experimental

Version 4.10.10 makes the Users page much shorter.

- **One row per account.** Each row shows the name, the servers they have a role on and when they last signed in. Open a row to change roles, Full Site Access, bans and details.
- **Saving keeps your place.** The account you changed stays open and shows the result.
- **The other sections fold away.** Invite links, Add an account, Merge two accounts, User Lockouts and Recent Discord Users open when you need them.

# Sana-Chan Version 4.10.9 Experimental

Version 4.10.9 lets you change many features at once on the Sana-Chan dashboard.

- **Checkboxes and one Apply button.** Tick what should be on, then apply it all together. The bar stays on screen, counts what you haven't applied yet and has an Undo button.
- **Only your changes are saved**, so a page left open doesn't undo a change made somewhere else.
- **Save buttons stay on screen** on Levels & Activity and Services too, as they were meant to.

# Sana-Chan Version 4.10.8 Experimental

Version 4.10.8 fixes the setup wizard in Discord.

- **Page 3 opens again.** Next failed with "Sana didn't respond in time", because the page listed more features than Discord allows in one menu. You now choose a group first, then tick the features in it. Saving one group leaves the others alone.
- **Presets keep your plugins.** Applying a setup preset no longer switches off plugins you turned on from the website.
- **Clean text.** Admin role, categories and approval queue no longer show stray brackets and quotes.
- **Join message:** Sana now says "Sana has connected."

# Sana-Chan Version 4.10.7 Experimental

Version 4.10.7 brings back `/repairpermissions`.

- **The command works again.** It was hidden from Discord's command list. It checks the submit, category, weekly, game summary, approval and error channels you set up, and says what is wrong and how to fix it. By default only people with Manage Server see it.
- **The permission alert points to it**, so you can check again right after a fix.

# Sana-Chan Version 4.10.6 Experimental

Version 4.10.6 fixes the permission alert, which told admins to run a command that isn't in Discord's list.

- **Clearer alert.** It says what the channel is used for, whether it was deleted or is hidden from Sana, and how to fix it, with a link to the website's Bot Access page.
- **Permission Check works from `/sana`.** Choose Moderation, then Permission Check, and Sana checks every channel you set up. Before, it only named hidden commands.
- **Fewer false alarms.** A short Discord outage no longer counts as a missing channel.
- The website's setup guide no longer mentions hidden commands.

# Sana-Chan Version 4.10.5 Experimental

Version 4.10.5 lets the site owner remove Sana from a server without being in it.

- **Bot Servers page.** Under Full Site Access, it lists every server Sana is in, read live from Discord, with member counts and a search box.
- **Remove Sana.** It asks you to confirm first, then she leaves right away, and the audit log records it. Settings, submissions and levels stay saved. To bring her back, someone who can manage that server invites her again.

# Sana-Chan Version 4.10.4 Experimental

Version 4.10.4 makes the Levels & Activity page easier to search.

- **Role and channel dropdowns are search boxes.** Click one to see everything, or type to narrow it down.
- **Find members by part of their name.** "Change a member's XP" lists up to 10 matching members with their level, XP and ID, so you no longer need the exact name or full ID.
- **"No XP" lists:** searching for a category also finds the channels in it, and a count shows how many matched.
- Word order, capitals, accents and fancy lettering don't matter.

# Sana-Chan Version 4.10.3 Experimental

Version 4.10.3 makes long tick lists searchable.

- **Search roles and channels.** Bot managers, and every other tick list on Sana's pages with more than six choices, has a search box. Capitals, accents and fancy lettering don't matter.
- **Nothing gets lost.** Choices hidden by a search stay ticked and are still saved, and a count shows how many are ticked.

# Sana-Chan Version 4.10.2 Experimental

Version 4.10.2 tidies the website's sidebar.

- **Everything for Sana is under Sana-Chan.** Essentials, Community Tools, Social Alerts, Games & Fun and Web3 are now groups inside the Sana-Chan section. Each opens and closes on its own, and the one with the current page opens by itself. Page addresses haven't changed.

# Sana-Chan Version 4.10.1 Experimental

Version 4.10.1 adds optional plugins to the website, based on MEE6's plugin list. They are all off until a server admin turns them on.

- **Community Tools:** Invite Tracker, Ticketing, Polls in Discord, Embed Messages, Search Anything, Help, Reminder, Statistics Channels and Temporary Channels.
- **Social Alerts:** Twitch, TikTok, X, Bluesky, YouTube, Reddit, Instagram, RSS, Kick and Podcast. TikTok, X and Instagram need the address of an RSS feed.
- **Games & Fun:** Giveaways, Birthdays, Economy and Monetize. Monetize uses the server owner's own payment link, and staff approve each payment; Sana never handles money.
- **Web3:** Crypto Queries, NFT Queries, NFT Sales & Listing, Gas Tracker and Gating (roles for what a wallet holds).
- **Switches:** each plugin, each optional group of settings, each thing you make and each slash command can be turned on or off. The new Commands page has every slash command; `/sana` and `/setup` always stay on. The Welcome Channel message and each achievement now have a switch too.
- **Bot Maker:** more triggers (messages, reactions, buttons, roles, voice and threads), conditions and actions, random texts, waits for the whole server, and duplicating.
- **Keys:** Twitch and Reddit alerts, some searches and counters, and NFT sales need keys in the server's `.env` file. `.env.example` lists them. Everything else works without.
- **Permissions:** some plugins need more Discord permissions. Each plugin's page and Bot Access show what is missing.
- **Statistics Channels:** turning a counter off deletes its channel.

# Sana-Chan Version 4.10.0 Experimental

Version 4.10.0 adds an Essentials section to the website. Everything new in it is off until a server admin turns it on.

- **Welcome & Goodbye:** a message or embed for new members with a picture of their avatar, an optional DM, roles for new members, and a goodbye message. Where members have to accept the rules first, Sana waits until they have.
- **Welcome Channel:** one message with a banner, sections and link buttons for the channel newcomers see first. Publishing again replaces the old one.
- **Moderator:** ten automatic rules (bad words, invites, links, spam, repeated text, mentions, emoji, capitals, zalgo and spoilers), warnings that can lead to a time out, kick or ban, and `/mod` commands. If the same action was already logged on a member, `/mod` shows it and asks first.
- **Achievements:** nine starters, or make your own with tiers, roles and XP as rewards. Members see theirs with `/achievements`.
- **Starboards:** up to ten, each with its own emoji, number of reactions and channels. Messages from private channels are never shown to everyone unless you choose that channel.
- **Honeypot:** a trap channel that removes anyone who posts in it, usually spam bots. Moderators, the owner and bots are left alone.
- **Reaction Roles, Levels and Member of the Week** also have a page here, with an on/off switch and a link to their settings.
- **Permissions:** Moderator and Honeypot can need Kick Members, Ban Members and Time Out Members. The invite link doesn't ask for them, so add them to Sana's role on servers that use these features. Bot Access shows what is missing.

# Sana-Chan Version 4.9.0 Experimental

Version 4.9.0 adds a Sana-Chan section to the website, with her main options in one place.

- **Dashboard:** turn each feature on or off for a server, with links to its settings.
- **Bot Maker:** make your own slash commands and automations without code. Start from a command, a phrase, or someone joining or leaving; then send a message, embed or DM, give or take a role, or react. Roles with moderator powers are never handed out.
- **Leaderboard:** give a server its own address, such as `/levels/my-server`, and a Join button.
- **Bot Personalizer:** change Sana's nickname, picture, banner and bio on one server. Her status is the same everywhere, so only Full Site Access can change it.
- **Settings:** bot manager roles, time zone, log and error channels, and whether the public pages show.
- **Premium:** Full Site Access can turn it on per server, with an optional end date. It raises the Bot Maker limits (commands from 10 to 80, automations from 5 to 50, actions in each from 3 to 10). There are no payments.
- **Emojis:** add, rename and delete a server's emoji.
- **Two new permissions:** the Emojis page needs Create Expressions and Manage Expressions. New invite links ask for them. On servers Sana is already in, add them to her role; Bot Access shows them as missing until you do.

# Sana-Chan Version 4.8.15 Experimental

Version 4.8.15 adds a mod action log that warns before the same action is logged twice.

- **Log an action from Discord with `/modlog`.** Pick the member and the action (warning, timeout, kick, ban, unban, timeout removed or note), and a form asks for the reason, plus a length for timeouts and bans.
- **Or from the website's new Mod Actions page** (Moderator section). It has the same form and a list of every logged action, which you can filter by member or action.
- **Already done before? You're asked first.** If the member already has the same kind of action logged in that server, Sana shows the earlier ones (who, when and why) and asks if you're sure, with **Yes, log it anyway** or **Cancel**. Nothing is saved until you say yes, and repeats are tagged on the website. Notes never trigger the warning.
- It's a new **Mod action log** service on the Services page, on by default. Only the server's moderators can use it.

# Sana-Chan Version 4.8.14 Experimental

Version 4.8.14 makes the Bot Access page tell you exactly what's wrong with a channel it can't find.

- **Threads and forum posts are checked properly.** Discord leaves them out of a server's channel list, so they used to show as "Channel not found". The page now asks Discord about each one and checks Sana's permissions through the channel it lives in (needing Send Messages in Threads rather than Send Messages). It also says when a thread is archived or locked.
- **A channel that really can't be used now says why:** it was deleted, Sana can't see it at all (private, and none of her roles are let in), or it belongs to a different server.

# Sana-Chan Version 4.8.13 Experimental

Version 4.8.13 adds a page that checks what Sana-Chan can actually do in a server.

- **New Bot Access page** (Server Owner → More → **Bot Access**). It reads Sana's roles and permissions live from Discord and shows:
  - **Her roles**, and which is her highest. She can only hand out roles below it.
  - **Server-wide permissions** she needs (View Audit Log, Manage Roles, Manage Messages, Change Nickname, Use External Emojis) and what each one is for.
  - **Every channel set up for her** (submit, error, categories, event log, level announcements and more), with any missing permission in that channel, including ones blocked by channel overrides. Deleted channels are flagged.
  - **Every role she hands out** (level rewards, reaction roles, Member of the Week), and whether she can actually give it. A role above her own, one Discord manages, or one that was deleted is flagged with how to fix it.
- The Bot Health page links to it when a permission is missing.

# Sana-Chan Version 4.8.12 Experimental

Version 4.8.12 lets you search the event log by role.

- **New Role filter** on the Event Log page. Type a role name (or pick one from the suggestions, which list every role added or removed recently) and choose whether it was **added**, **removed**, or either. For example, "Rewarded VIP" + "Removed" lists everyone who lost that role. Upper and lower case don't matter, and part of a name works too.
- Only the roles that actually changed are matched, so members who simply had the role during some other change don't show up.
- With "Added or removed", the role being created, renamed or deleted is listed too.

# Sana-Chan Version 4.8.11 Experimental

Version 4.8.11 makes it easier to follow one person through the event log.

- **Sort by person.** The Event Log page has a new "Sort by" choice: newest first, oldest first, who did it (A to Z), or who was affected (A to Z). Events with no name go last. The CSV export uses the same order.
- **Click a name to see their history.** Click the member affected to see everything that happened to them, or the person after "by" to see everything they did. Your other filters stay as they are.
- **Name suggestions.** The "Member affected" and "Done by" boxes suggest names from the log, with how many events each person has.

# Sana-Chan Version 4.8.10 Experimental

Version 4.8.10 fills in who made older changes in the event log.

- **New "Fill in missing names" button** on the Event Log page. It goes through events from the last 45 days that don't say who did them, finds the matching entry in Discord's audit log (same member, channel or role, within two minutes), and adds the name and reason. It covers role changes, nicknames, timeouts, bans, unbans, bulk deletes, and channel and role changes. Discord only keeps its audit log for 45 days, so older events stay unknown.
- Old nickname changes that were put down to the member themselves are checked too, and corrected when a moderator actually made the change.
- If Sana can't read a server's audit log (for example, it lacks View Audit Log), the page says which server and why.
- The browser tests now also check the Event Log and Bot Health pages.

# Sana-Chan Version 4.8.9 Experimental

Version 4.8.9 makes the event log show who made each change more reliably.

- **"By …" on more events.** Discord often sends a change a moment before it writes the matching audit-log entry, so Sana used to look too early and find nothing. It now checks again after a few seconds before giving up. This mostly affected role changes, nicknames, timeouts and server changes.
- **Role changes and timeouts say when the person is unknown** ("by unknown (no audit-log entry)") instead of leaving it out.
- **Missing View Audit Log permission shows on the Bot Health page**, so you know why the event log can't name anyone.

# Sana-Chan Version 4.8.8 Experimental

Version 4.8.8 is a tidy-up across the whole project: safer, faster, easier to release, and tested in a real browser.

- **New Bot health page** (Server Owner → **Bot Health**). It shows whether the bot is running and lists what it ran into: missing permissions, submissions it could not repost, Discord asking it to slow down, and command errors, with the server, channel and how often it happened. Repeats within 10 minutes are counted rather than listed again. Mark a problem fixed once you've sorted it, and it comes back if it happens again. Member cooldowns hit in the last day are listed too.
- **Public data feeds are protected.** Answers are kept for 30 seconds and shared between visitors, and any change made on the website shows at once. Each visitor gets 120 uncached feed requests a minute; past that they're asked to wait (429 with Retry-After).
- **Faster custom pages.** Sealed-off pages now link the site's stylesheets instead of carrying a 50 KB copy, so browsers load them once and reuse them.
- **Accessibility fixes** found by a new automatic check: every page declares its language, the sidebar health badge has readable contrast, and links inside text are underlined.
- **Website editor**: signed-out visitors are sent to sign in before anything else is shown.
- **The old admin key** (SDAC_ADMIN_KEY) opens nothing by itself; staff always sign in. It's now compared in constant time, and the dead code that checked it alone is gone. You can remove it from the env file.
- **Theme styles cleaned up.** 171 of the 471 `!important` flags in the theme are gone. Each was removed only after a browser check showed no style change on any page, in light and dark mode, at desktop and phone width, both one at a time and all together. The sidebar styles are unchanged.
- **Less database work.** Feature tables are checked once at start-up instead of on every request, using one shared helper.
- **`config.json` is no longer in the repository.** A `config.example.json` shows the format. Your own `config.json` stays where it is; the installers still create one if it's missing.
- **One list of modules.** `app_modules.txt` lists every Python module. The installers, update scripts and release checks all read it, so a new module can no longer be left out of an update.
- **Simpler releases.** The release scripts update the `server/` copy themselves and keep the app source archive in the release commit.
- **Real browser tests.** `e2e/` now runs a throwaway copy of the site and checks public and admin pages, the app helper, light/dark mode, custom pages and the data feeds in a real browser, with an accessibility scan on each page. Another test loads every page of the site, signed out and as the site owner, using the site's own list of pages.
- `dashboard.py` is smaller: the data feeds, CSV downloads, install files and Bot health page now live in their own modules.

# Sana-Chan Version 4.8.7 Experimental

Version 4.8.7 makes Custom Pages much easier to build, share and manage.

- **Use Sana's data in your pages.** Sealed-off pages can now read Sana's public data with `fetch()`: public servers, each server's latest submissions with their pictures and videos, XP leaderboards, the guessing leaderboard, events and quotes. The editor lists every feed under "Sana's data your page can use", so most pages no longer need Trusted.
- **New XP leaderboard feed** at `/api/levels/SERVER_ID` for servers with public levels.
- **Link previews.** Give each page a description and a picture, and Discord shows a proper preview card when someone pastes the link. The editor shows how the card will look.
- **A real code editor.** Code is coloured, lines are numbered, the next line keeps your indent, Tab and Shift+Tab indent whole blocks, and the status line shows where the matching bracket is. Ctrl+F opens find and replace. Everything is built in; nothing loads from other websites.
- **Start from a template:** event with a countdown, rules, links, latest submissions gallery, XP leaderboard, or a simple page.
- **Better preview.** See the page at phone, tablet or full width, and tick "With the website around it" to see it inside the site's menu and theme before saving.
- **Scheduled publishing.** Pick a time for a page to go live and a time for it to come down. A scheduled publish keeps the code as it was when you scheduled it, so you can keep editing.
- **Change a page's address** and the old address forwards to the new one. **Duplicate** makes an unpublished copy of any page.
- **Compare versions.** See exactly which lines changed between the published page, the draft and any saved version.
- **Better file list.** Pictures show a thumbnail, each file says which pages use it, there's a copy-address button, and the total space used is shown.

# Sana-Chan Version 4.8.6 Experimental

Version 4.8.6 adds Custom Pages: people with Full Site Access can build whole website pages from scratch.

- **Anything goes.** Write your own HTML, CSS and JavaScript. Scripts, iframes, YouTube and Twitch embeds, outside fonts, forms and animations all work, and nothing is filtered out.
- **Each page gets its own address**, like `/p/event-rules`. Find the tool under Full Site Access → **Custom Pages**.
- **Two layouts.** "Inside the website" keeps the menu and theme around your page. "Blank page" shows only your code, from `<!DOCTYPE html>` down.
- **Live preview, drafts and history.** The editor shows a preview as you type, and pages stay hidden until you publish. Each save and publish is kept, so you can put an old version back.
- **Choose who can see each page:** everyone, signed-in users, moderators and up, or Full Site Access only. A page can also be added to the website menu under "Pages".
- **Upload files** (pictures, fonts, scripts, up to 25 MB each) and use them in your pages.
- **Sealed off by default.** Pages run in a sealed box: their scripts work, but they can't use anyone's login on the website. Tick **Trusted** only for a page that needs to act as the person viewing it. Trusted pages are listed at the top of Custom Pages.
- Only Full Site Access can make, change or delete custom pages, and every change is recorded in the audit log.

# Sana-Chan Version 4.8.5 Experimental

Version 4.8.5 gives the website its own look and makes it easier to use on phones and with screen readers.

- **Sana's own colour.** Buttons, links and the active menu item are now one rose colour instead of the default blue and purple. Server owners who picked their own colours on the Theme page keep them.
- **Easier to read.** Grey text in the light theme is darker, so hints and labels are readable. Text uses six sizes and spacing follows a regular scale, so pages look calmer.
- **"Edit This Page" no longer covers the light/dark switch**, and its text is now readable.
- **Better on phones.** The server picker no longer makes iPhones zoom in, and buttons and fields are at least 44px tall on touch screens. The Settings links on the Services page are now proper buttons.
- **Screen readers can name every field.** Settings fields, search boxes and the sign-in code box now have labels, and table headings are marked up properly.
- **Clearer admin home.** "At a glance" and the release banner are a plain row of figures, and the health score says what it is out of ("7 / 16") and links to the health page.
- **Empty pages say what to do next**, for example "No submissions here yet. Members can add the first one with /submit."
- The design rules are written down in `DESIGN.md`.

# Sana-Chan Version 4.8.4 Experimental

Version 4.8.4 adds moderator alerts: moderators who opt in get a DM from Sana when something they choose happens in the server.

- **Each event is a separate choice.** Bans, unbans, kicks, timeouts and timeouts lifted early, plus joins, leaves, nickname and role changes, message edits and deletions, and channel, role and invite changes. Tick just the ones you want.
- **Opt in from Discord or the website.** In the server, `/modalerts` opens a private menu to pick events, with "Just moderation", "Send me a test" (to check Sana can DM you) and "Turn all off" buttons. On the website, the Event Log page has a new **Alerts sent to you** section with the same choices, grouped and explained.
- **Off for everyone until they opt in**, and set separately for each server.
- **Only for moderators.** Alerts only go to people still in the server who are still moderators there: a moderation permission in Discord (Timeout, Kick or Ban Members, Manage Messages, Manage Server or Administrator), or a moderator role for that server on the website. If someone stops being a moderator, their alerts stop.
- **No alerts about yourself.** A moderator isn't told about a ban or timeout they did.
- Each alert looks like the event log post, with the server's name, who it was, who did it and the reason. Website accounts need a linked Discord account (sign in with Discord once) to get alerts.

# Sana-Chan Version 4.8.3 Experimental

Version 4.8.3 makes reaction roles more reliable and easier to set up.

- **Members are told what happened.** With buttons or a dropdown, Sana privately tells the member exactly which roles they got or lost. If something blocks it, she says why: the role was deleted, or it's above Sana's role and a moderator needs to move her role higher.
- **"Just one" emoji panels tidy up.** When a member reacts with a new choice, Sana takes back their old reaction, so the panel always shows what they really picked. This needs Manage Messages in that channel; without it the roles still swap.
- **Choices keep their order** when you edit a panel, and editing only takes back the reactions you removed instead of redoing all of them.
- **Panels show their title** in button and dropdown style too, plus a short line telling members how to use the panel.
- **Deleted panels can be brought back.** If a panel's Discord message gets deleted, the page says so and offers "Post it again" with the same choices. Before, editing a panel could delete its Discord message if a reaction failed; now the panel is kept.
- **Problem roles are greyed out.** Roles above Sana's role, or with moderator powers, can't be picked, with the reason shown next to them, and a note at the top says how many roles need Sana's role moved higher. Each saved panel lists its roles and flags any that can no longer be given.
- **An easier page.** The page now uses click-to-choose cards for how members pick (buttons, dropdown or reactions) and how many roles they can have, numbered choices with a Remove button, the same role can't be added twice, and the error messages are clearer.

# Sana-Chan Version 4.8.2 Experimental

Version 4.8.2 makes it obvious which channels and roles get no XP on the Levels & Activity page.

- **Every row says what it does.** Ticked channels and roles turn red and say "No XP"; the rest say "XP counts" in green. Channels inside a ticked category say "No XP (category)", so you can see what a category covers.
- **A clear summary.** Above each list it says, for example, "No XP for 2 channels (plus 3 channels in chosen categories)", with each choice as a red tag you can click to remove.
- **Show chosen only** hides everything that isn't ticked, and **Clear all** unticks the whole list.
- Readable in both the dark and light themes.

# Sana-Chan Version 4.8.1 Experimental

Version 4.8.1 makes the "Levels & XP" settings on the Levels & Activity page easier to use.

- **Grouped into steps.** The settings are split into "Level-up messages", "How fast members level up", "Where XP doesn't count", "Voice chat" and "What /rank shows", each with a short explanation.
- **Clearer choices.** Where level-up messages go and what `/rank` shows are now cards to click, each saying what it does. The channel picker only appears when you choose "One channel", the message box is hidden when you choose "Don't announce", and the voice XP amount only appears when voice XP is on.
- **Level-up message helpers.** Buttons add the member, their name, the level or the server name to the message, and a preview shows how it will look in Discord.
- **XP speed.** A slider and presets (slower, normal, faster, much faster) replace the bare number box, with a plain explanation of about how many messages it takes to reach levels 5, 10 and 20.
- **No-XP channels and roles.** The hard-to-use multi-select boxes are now searchable tick-box lists, with the chosen channels and roles shown as tags you can click to remove. Whole categories are marked as such.
- The Save button stays in view at the bottom while you scroll, with a reminder when you have unsaved changes.

# Sana-Chan Version 4.8.0 Experimental

Version 4.8.0 adds voice chat XP, rank card colours and backgrounds, seasons and undo to levels, and splits `bot.py` into smaller files.

- **XP for voice chat (off until you turn it on).** On the Levels & Activity page, tick "Give XP for time in voice chat" and choose the XP per minute (5 by default). Members earn it every minute they are in a voice channel with at least one other person who isn't deafened. Deafened members, the AFK channel, bots and the no-XP channels and roles get none, and the XP rate and role bonuses apply. A minute in voice counts as an active day for streaks and member of the week. Level-ups from voice are posted in the voice channel's chat. `/rank` shows each member's time in voice.
- **Rank card colour and background.** Choose the card's colour and upload a background picture on the Levels & Activity page, with a live preview. Members can pick their own colour with the new `/rankcolor` command (a code like `#ff66aa` or a name like `pink`; `reset` goes back to the server's colour), unless you turn that off.
- **Seasons.** Seasons can last a month or a quarter, or you can end one yourself with "End the season now". When a season ends, Sana saves its final leaderboard (shown under "Past seasons" on the public leaderboard page) and everyone's XP, messages and voice time start again from 0. Streaks, member of the week and server anniversaries are kept. Sana can post the final top 10 in a channel and, if you choose, take level roles away. Seasons are off unless you turn them on.
- **Undo.** The Levels & Activity page lists recent XP changes made with `/xp` or on the website, each with an Undo button. Undo reverses only what the change did, so XP the member earned since is kept. The most recent season end and the MEE6 import can be undone too; level roles are updated to match.
- **`bot.py` is split into smaller files.** `bot.py` went from about 17,000 lines to about 1,000. The rest moved into 11 part files (`bot_menus.py`, `bot_core.py`, `bot_admin_commands.py`, `bot_level_commands.py`, `bot_game_commands.py` and others), which `bot.py` runs in place. The code is unchanged: putting the parts back gives exactly the same program. The installers, `sana-update` and the release checks all include the new files.
- **Release checks catch Windows line endings in shell scripts.** A Linux script with Windows line endings fails to run on the server. The release check now fails if any shell script has them. It found six on the release PC, which were fixed; none had reached a release.

# Sana-Chan Version 4.7.0 Experimental

Version 4.7.0 adds MEE6-style extras to levels, and moves the website's page templates out of the main code files.

- **Picture rank cards.** `/rank` now shows a card with the member's avatar, rank, level, a progress bar, total XP and streak. A server can switch back to the text card on the Levels & Activity page ("/rank shows"). If the picture can't be drawn, Sana sends the text card instead.
- **Change a member's XP.** Admins can add or remove XP, or set someone's XP or level, with the new `/xp` command (needs Manage Server) or on the Levels & Activity page. Level roles are updated straight away; lowering someone's level takes away the level roles above it. The change doesn't count as activity, so streaks and member of the week are not affected. Every change is written to the audit log.
- **XP bonuses for roles.** Give members with certain roles more XP per message, for example 1.5x for server boosters (up to 5x). If a member has more than one, the biggest bonus counts. It is multiplied by the server's XP rate.
- **Warnings for roles Sana can't give.** The Levels & Activity page now says when Sana is missing the Manage Roles permission, and marks each level role (and the member of the week role) that sits above Sana's own role or belongs to an app.
- **The once-a-minute XP limit survives restarts.** Sana now checks the saved time of each member's last XP, so restarting Sana no longer lets anyone earn XP early.
- **Smaller main files.** The website's 58 page templates moved from `dashboard.py` to the new `dashboard_templates.py`, and the bot's fixed menus, help text and table lists moved from `bot.py` to the new `bot_constants.py`. `dashboard.py` is about 7,300 lines shorter. Nothing about how they work changed; every moved template and table was checked to be identical.
- The release script now works when started from Git Bash (it used Git Bash's `tar`, which can't read Windows paths).

# Sana-Chan Version 4.6.2 Experimental

Version 4.6.2 adds Change Nickname to the permissions Sana asks for when it is invited.

- **The "Invite Sana" link now includes Change Nickname** (permissions number `277361323200`, was `277294214336`). Sana uses it to set its own nickname from setup.
- Servers Sana is already in keep their old permissions: re-invite Sana with the new link, or give Sana's role Change Nickname under Server Settings > Roles.
- If your `.env` still has an older Sana number in `SDAC_BOT_PERMISSIONS` (`277294214336`, `277025778880` or `274878221376`), Sana uses the new number instead. Any other value you set is still used as it is.

# Sana-Chan Version 4.6.1 Experimental

Version 4.6.1 adds Manage Roles to the permissions Sana asks for when it is invited.

- **The "Invite Sana" link now includes Manage Roles** (permissions number `277294214336`, was `277025778880`). Level roles, the member of the week role and reaction roles all need it.
- **Servers Sana is already in keep their old permissions.** Discord only applies permissions when the bot is invited. Either open the new invite link again (re-inviting keeps all of Sana's settings and data) or give Sana's role Manage Roles under Server Settings > Roles. Either way, move Sana's role above the level roles.
- If your `.env` still has `SDAC_BOT_PERMISSIONS=277025778880` or `274878221376` (copied from an old example file), Sana now uses the new number instead. Any other value you set is still used as it is.

# Sana-Chan Version 4.6.0 Experimental

Version 4.6.0 adds levels and activity features, and a Services page that turns each of Sana's services on or off.

- **Services page** (Server Owner menu). Every Sana service has an on/off switch for each server: submissions, approval queue, weekly posts, guessing games, anime profiles, events and meetups, polls, daily quotes, levels, activity streaks, member of the week, anniversaries, event log, reaction roles and the website galleries and leaderboards. A service that is off stops in Discord (its commands and `/sana` buttons explain that it is off) and on the website. Its data is kept. Existing services stay on; the new ones start off. The old Enabled/Disabled boxes on the Settings page moved here.
- **Levels & XP.** Members get 15-25 XP for a message, at most once a minute, and level up on the same curve MEE6 uses. Options:
  - Level-up message in the same channel, a set channel, a DM, or nowhere, with your own wording.
  - An XP rate.
  - Channels, categories and roles that get no XP.
  - New commands: `/rank` and `/leaderboard`.
- **Level roles.** Set up the role given at each level. Members can keep earlier level roles or only the highest one. Roles can be given back when a member rejoins. A "check everyone's roles" button adds any missing ones. Sana needs the **Manage Roles** permission, and its role must sit above the level roles. From 4.6.1 Sana's invite link asks for it; on servers that invited Sana earlier, grant it to Sana's role in Discord.
- **One-time MEE6 import.** On the Levels & Activity page, Sana reads the server's public MEE6 leaderboard, or a saved copy of it if MEE6 blocks the request. You see a preview before anything is saved. Each member's MEE6 XP, level and message count becomes their starting point, and MEE6's level roles can be brought across. Importing again replaces the earlier import instead of adding to it. Switch off MEE6's levelling once Sana takes over, so members don't get two sets of level-up messages.
- **Daily activity streaks.** Counts how many days in a row each member has earned XP, in the server's time zone. The top 10 current and best streaks are on `/leaderboard` and the website.
- **Member of the week.** On a day and time you choose, Sana picks the member with the best score for the past 7 days: XP gained, plus 10% for each day active. Steady activity beats one busy evening. Last week's winner can be skipped. The winner is posted in a channel you pick, and can get a role that moves to each new winner.
- **Server anniversaries.** Every day Sana congratulates members who joined on that date in an earlier year, in one message with each member's year count. Members who joined on 29 February are congratulated on 28 February in other years. Sana remembers the earliest join date it has seen, so leaving and rejoining doesn't reset it from then on.
- **Public leaderboard** at `/levels/<server id>` (and a list at `/levels`). It shows levels, top 10 streaks and recent members of the week, and is linked from "Leaderboards" in the User menu. It respects the server's public stats setting.
- Privacy: Sana stores only XP and message counts per day, never what members wrote.

# Sana-Chan Version 4.5.9 Experimental

Version 4.5.9 tidies the website: a shorter menu, consistent light and dark modes, and one real bug fix.

- **Game Library tags are saved again.** Tags typed when adding, editing or bulk-importing a library item were silently thrown away, because a second function with the same name had replaced the one that reads them.
- **Shorter menu.** 16 rarely used pages (launch and release checklists, preview and test pages, Launch Scores, Training Mode, Theme Presets, Layout) are no longer listed in the sidebar. They still work, and they show up as soon as you type their name in "Find a page". Theme Presets is also linked from the Theme page.
- **Light and dark mode look the same on every page.** 57 old rules that forced dark mode were removed. They made scrollbars and form controls dark on light-mode pages. Leftover dark panels on the Theme, Layout, UI Preview, Website Editor and Reaction Roles pages now follow the chosen mode, and red "problem" text is easier to read in dark mode.
- **The Users page lists accounts by rank:** active accounts first, highest role first, then by name.
- Code clean-up: unused imports and variables removed. The code checker now finds nothing in the bot or the website.
- Correction to the 4.5.7 notes: the broken `/startlibrarygame` command was only available on servers that turned off simplified commands (`SANA_SIMPLIFIED_COMMANDS=0`). The "Start Library Game" button in `/sana` was not affected.

# Sana-Chan Version 4.5.8 Experimental

Version 4.5.8 makes the bot and the website lighter under load.

- **`/guess` no longer keeps the database locked while it replies on Discord.** Before, a slow reply from Discord also held up website saves (and other bot commands) until Discord answered. Guesses are now checked and stored in the background, then Sana replies. Daily quote 👍/👎 votes are stored the same way.
- **Pages are about half the size.** The website's shared styling used to be copied into every page (about 40 KB each time). It is now two files that the browser downloads once and keeps, so moving between pages is quicker, especially on phones. A new release gives the files new names, so browsers never use an outdated copy.

# Sana-Chan Version 4.5.7 Experimental

Version 4.5.7 fixes bugs found in a review of the bot and website, and makes pages load with fewer database reads.

- **`/startlibrarygame` works again.** It posted the game and then failed every time, so the game never started and the message was left in the channel.
- **The Live Status page and the support manifest download no longer crash.**
- **The Theme page no longer shows a stray "When / Tag" filter** copied from the Events page.
- **Sign-in cookies are HTTPS-only** when your public address (`SANA_PUBLIC_URL` or `SANA_DOMAIN`) is HTTPS, so a login is never sent over plain HTTP. To test over plain HTTP anyway, set `SDAC_SECURE_COOKIES=0`.
- **Settings are read from the database once per page** instead of 6 or 7 times.
- The Android app's build tools were updated, which clears all of GitHub's security warnings for this repository. They only affected building the app, not the bot or the website.
- New check: every Python file is scanned for names that don't exist, the kind of mistake behind the two crashes above.

# Sana-Chan Version 4.5.6 Experimental

Version 4.5.6 fixes the permissions Sana asks for when it is invited to a server.

- **The "Invite Sana" link now asks for every permission Sana uses** (permissions number `277025778880`). The old link (`274878221376`) left out Manage Messages, Read Message History, View Audit Log and Use Slash Commands, so on servers invited with it Sana could not delete reposts, and the Event Log could not show who kicked, banned or timed out someone. `DISCORD_PERMISSIONS.md` now lists the same permissions as the link.
- **Servers Sana is already in keep their old permissions.** Discord only applies permissions when the bot is invited. To fix an existing server, either open the new invite link again (re-inviting keeps all of Sana's settings and data) or give Sana's role Manage Messages, Read Message History and View Audit Log under Server Settings > Roles.
- If your `.env` still has `SDAC_BOT_PERMISSIONS=274878221376` (copied from the old example file), Sana now uses the new number instead. Any other value you set is still used as it is.

# Sana-Chan Version 4.5.5 Experimental

Version 4.5.5 brings back the Theme page colours.

- **Theme colours you set now replace the website's own colours**, in both light and dark mode. Each colour on the Theme page has a "Use this colour" tick box (picking a colour ticks it). Untick a colour to go back to the normal look for it. Theme presets other than Sana Default set their colours this way too.
- Colours saved by older versions that were still at the old default count as not set, so updating doesn't change how your site looks unless you had picked your own colours.

# Sana-Chan Version 4.5.4 Experimental

Version 4.5.4 makes website accounts and roles simpler. Nothing to do when you update: existing roles move over automatically on the first start.

- **One role per server, kept in one place.** An account's role used to be stored three ways (an overall role, a list of servers, and per-server roles), and they could disagree. Now each account has exactly one role on each server, plus an optional **Full Site Access** switch that covers every server. When you update, Sana combines the old values: nobody loses access, and the highest role wins.
- **Role changes apply straight away.** Sessions no longer keep a copy of your role, so promoting or demoting someone takes effect on their next click, without signing out and in again.
- **New Users page.** Every account is one row with a role dropdown for each server you manage (pick a role and it saves). Admins can give roles up to Moderator on their own servers; Server Owners can give any server role; only people with Full Site Access can give Full Site Access. Nobody can change their own role, and the primary owner always keeps Full Site Access. Search, add, merge, ban and lockouts are on the same page; the account list on the Settings page now points here.
- **Invite links.** On the Users page, create a link that gives a role on one server (lasts 1, 7 or 30 days or for ever, with an optional use limit). The person opens it, signs in, creates an account or uses Discord, and gets the role. An invite never lowers a role someone already has, and you can turn a link off at any time.
- **One sign-in.** Signing in with a password, Discord, a login code or the app now all start the same kind of session, and signing out of the admin pages or your account page signs you out of both.
- `scripts/reset_admin_login.py --role` now sets per-server roles (for `--guild-ids`, or every configured server when left blank); `--role bot_owner` gives Full Site Access.

# Sana-Chan Version 4.5.3 Experimental

Version 4.5.3 changes how Sana stores its data. Nothing to do when you update: your settings move over automatically on the first start.

- **Settings are now kept in the database.** Server settings (channels, categories, features, limits) used to live only in `config.json`, which the bot and the website each rewrote in full. A change saved on the website could be undone by the bot a moment later, because the bot kept an older copy in memory and saved that. Each setting is now its own database row, and a save only writes what actually changed, so the bot and the website no longer overwrite each other. The bot picks up website changes within 15 seconds, and straight away when someone runs a command.
- **`config.json` is imported once, then kept as a read-only copy.** On the first start after updating, Sana copies your existing `config.json` into the database. After that the file is rewritten after every change so backups, recovery bundles and support tools keep working, but editing it by hand does nothing: change settings on the website or with slash commands. To load settings from a file on purpose: `venv/bin/python settings_store.py import FILE`; to print them: `venv/bin/python settings_store.py export`. "Restore latest config backup" on the website still works.
- **One database layout.** Every table, column and index is now written down once, in `database_schema.py`, instead of being spread over the bot, the website and the upgrade steps. New installs and updated installs end up with the same database.

# Sana-Chan Version 4.5.2 Experimental

Version 4.5.2 closes two account security gaps.

- **No built-in owner name any more.** Older versions treated the username `baytae` as the site owner on every install, so on a new install whoever signed up with that name got Full Site Access. Owners are now only real accounts marked as owners. When you update, an existing owner account becomes the protected "primary owner" (an account named `baytae` if it exists, otherwise the oldest Full Site Access account), and the leftover built-in entry is removed.
- **New installs ask for the owner's username** (no default) and create that account as the primary owner. To make an account the primary owner from the server shell: `venv/bin/python scripts/reset_admin_login.py --username NAME --no-password --primary-owner`
- **Bot-owner Discord commands** now work for the bot application's owner (or its Developer Portal team) and for Discord accounts linked to a Full Site Access website account, instead of anyone whose Discord username is `baytae`.
- **Accounts are checked on every page load.** Disabling, banning or deleting an account signs that person out on their next click, and changing a password (by the user, a password reset, an admin or the server shell) signs out that account's older sessions. Before, a session kept working for up to 30 days.

# Sana-Chan Version 4.5.1 Experimental

Version 4.5.1 fixes Event Log filtering in desktop Chrome.

- pressing Filter could show "Sana could not be reached" (or, before 4.4.100, the guest home page) in desktop Chrome while it worked on phones. The site's app helper was loading pages itself, and browser blockers stopped those requests. The helper no longer handles page loads at all, so the browser loads every page directly like a normal website; "Install app" still works

# Sana-Chan Version 4.5.0 Official

Version 4.5.0 makes everything from the 4.4.1 to 4.4.100 experimental builds an official release for live servers. `latest-experimental` points at this release too, so servers on either channel get it.

## What's new since 4.4.0

- **New website look:** light and dark modes, a cleaner sidebar with a shorter menu (six main pages per section, the rest under "More"), and sign-in pages as one small card
- **Event Log:** message edits and deletions, joins and leaves, moderation, and channel, role and invite changes, with filters (including several categories at once), CSV export and an optional Discord log channel
- **Accounts:** forgot-password resets, account-controlled notifications, a unified submission history and clearer full-site access roles
- **Reaction roles:** dashboard-managed panels with buttons, dropdowns or reactions, custom server emojis, a searchable emoji picker and editing of existing panels
- **Events and meetups:** public pages with approval, guided `/createevent` and `/createmeetup` submissions, scheduled reminders and RSVP roles
- **Server website editor:** per-server pages with direct edit links for server admins
- **Anime profiles:** secure MyAnimeList and AniList connections, imports and list export, viewable from the `/sana` menu
- **Guessing games:** bulk Game Library selection, `DD:HH:MM` schedule repeats and adjustable hint timing
- **Guided `/sana` menu:** setup wizard, submission controls, saved guessing channel and a Website button
- **Smaller installs:** PostgreSQL, Sentry and .7z/.rar import packages are only installed when the server's env file turns them on (`SDAC_DATABASE_URL`, `SENTRY_DSN`, `SANA_ARCHIVE_IMPORTS=1`)
- **Reliability and security:** a one-line Linux installer, safer submission delivery and recovery, clearer Discord permission errors, and pages no longer turn into the guest home page when a load fails

# Sana-Chan Version 4.4.100 Experimental

Version 4.4.100 fixes pages that sometimes turned into the guest home page.

- if a page failed to load (for example after pressing Filter on the Event Log), the installed-app helper showed an old saved copy of the public home page, so it looked like you had been signed out as a guest. It now tries the page again, and if it still fails it shows a "Sana could not be reached" page with a Try again button
- the helper no longer saves copies of pages at all, and old saved copies are deleted the next time the site is opened, so no stale or admin pages are kept on the device

# Sana-Chan Version 4.4.99 Experimental

Version 4.4.99 shortens the website menu and makes Sana smaller to install.

- each menu section now shows its six most used pages; the rest are in one closed "More" group, and "Find a page" still finds every page
- the public menu is one section instead of two, and duplicate links (Staff Home, Server Switcher, repeated Command Center and Notifications) are gone
- Change Server, Refresh Discord Servers and Access Debug are now under "Account tools"
- tables fill the page width again on desktop
- every page loads about 20 KB less CSS: the leftover neon styling the new look replaced has been removed
- smaller installs: PostgreSQL (psycopg), Sentry and .7z/.rar import packages moved to `requirements-optional.txt`. The installer and `sana-update` only add one when the server's env file turns it on: `SDAC_DATABASE_URL` for PostgreSQL, `SENTRY_DSN` for Sentry, `SANA_ARCHIVE_IMPORTS=1` for .7z/.rar imports. Servers that already have them keep them. Docker images still include them.

# Sana-Chan Version 4.4.98 Experimental

Version 4.4.98 gives the website a cleaner look modelled on the StreamBot dashboard.

- light grey pages with white cards and soft shadows, blue buttons and links, and a plain system font
- a dark mode button in the top right corner; it follows your device's setting until you pick one, and remembers your choice
- a simpler sidebar with blue highlights for the page you're on
- sign-in pages show one small card in the middle of the page
- tables, forms, alerts and the Event Log use the same colours in both modes
- the Theme page's colour settings no longer change the site's colours

# Sana-Chan Version 4.4.97 Experimental

Version 4.4.97 lets the Event Log filter by several categories at once.

- the Event Log page's Category dropdown is now checkboxes: tick any mix of Messages, Members, Moderation, and Channels, roles & invites
- nothing ticked still shows every category
- the ticked categories carry through page changes and CSV export, and older single-category links keep working

# Sana-Chan Version 4.4.96 Experimental
# Sana-Chan Version 4.4.95 Experimental
# Sana-Chan Version 4.4.94 Experimental
# Sana-Chan Version 4.4.93 Experimental

Version 4.4.93 fixes `/createevent` and `/createmeetup` modal submissions by handing off to the second step through a button, as required by Discord's interaction flow.

- saves event basics and presents an owner-only Continue button
- opens the details modal from the button interaction instead of the modal submission response
- keeps the event and meetup command flow available on Discord

# Sana-Chan Version 4.4.92 Experimental

Version 4.4.92 removes duplicate event and meetup commands from Discord's command picker by keeping those fast synced commands server scoped.

- keeps `/createevent` and `/createmeetup` available as server commands
- removes their duplicate global registrations during slash command sync
- retains the event and meetup RSVP role approval workflow from 4.4.91

# Sana-Chan Version 4.4.91 Experimental

Version 4.4.91 fixes event and meetup RSVP role availability and publishes their slash commands as server-local commands during sync for immediate visibility.

- keeps RSVP role controls available for pending and approved event/meetup submissions
- lets moderators create an RSVP role post for an already approved listing
- publishes `/createevent` and `/createmeetup` as guild commands as well as globals
- documents the Manage Roles permission and role hierarchy required for self-assignable roles

# Sana-Chan Version 4.4.90 Experimental

# Sana-Chan Version 4.4.89 Experimental

Version 4.4.89 fixes an internal server error on the Moderator Workspace caused by reading dashboard summary values as object properties instead of dictionary keys.

- restores the Moderator Workspace review queue overview
- keeps the correction synchronized between the main and server dashboard copies

# Sana-Chan Version 4.4.88 Experimental

Version 4.4.88 improves moderator workflows, dashboard navigation, website page recovery, and community event sharing.

- adds queue counts and direct review links for media, reports, events, meetups, and quotes
- adds dashboard page search and improved sidebar accessibility state
- saves up to 20 published website page versions per page and supports audited restore
- adds downloadable calendar files for scheduled community events and meetups

Version 4.4.87 lets moderators optionally create an event or meetup RSVP reaction-role post when approving a submission.

- adds a role picker to event and meetup moderation approval
- posts a 🎟️ reaction-role message in the configured Discord announcement channel
- removes linked role panels if the event or meetup is rejected or deleted

---

# Sana-Chan Version 4.4.86 Experimental

Version 4.4.86 fixes the Discord command sync controls so they publish global commands, including `/createevent` and `/createmeetup`, as well as the server-specific command alias.

- makes Sync Commands publish the global command list and the server-specific alias
- reports the number of global and server commands published

---

# Sana-Chan Version 4.4.85 Experimental

Version 4.4.85 adds guided community event and meetup submissions with scheduled reminders.

- adds `/createevent` and `/createmeetup` step-by-step Discord forms
- lets web and Discord submitters choose up to five reminder times for moderator-approved listings
- posts reminders at the selected times and cancels them when a listing is rejected or deleted
- adds a forward database migration for persistent reminder queues and retries
- verifies reminder schema upgrades and the new slash commands during release checks

---

# Sana-Chan Version 4.4.84 Experimental

Version 4.4.84 adds direct page editing links for server admins.

- adds a top-right “Edit This Page” button to supported public pages for server Admins and above
- opens the editor on the page and server currently being viewed
- lets admins change the existing page heading while preserving the page's built-in layout and behavior
- expands the editor to cover the server directory, server profiles, public stats, guessing leaderboard, and achievements

---

# Sana-Chan Version 4.4.83 Experimental

Version 4.4.83 adds a per-server website editor inspired by Square's section-based editor.

- lets moderators draft, preview, reorder, and publish text and image sections on supported website pages
- lets Admin, Owner, and Bot Owner roles add or edit HTML blocks for the selected server
- sanitizes HTML before it is previewed or published, removing scripts, inline styles, embedded content, and unsafe links
- lets moderators edit the reaction-role instruction text
- records page changes in the admin audit log

---

# Sana-Chan Version 4.4.82 Experimental

Version 4.4.82 condenses dashboard navigation into nested collapsible groups.

- groups User, Moderator, Server Owner, Full Site Access, public, and cross-server links by task
- opens the group for the current page and keeps other groups collapsed
- removes duplicate links when the same destination is already shown in a higher-priority section

---
# Sana-Chan Version 4.4.81 Experimental

Version 4.4.81 adds moderator-defined labels for button and dropdown role options.

- provides an optional display label on each option, defaulting to the role name
- keeps the panel title internal for button and dropdown styles
- shows the description and configured labels to members

---
# Sana-Chan Version 4.4.80 Experimental

Version 4.4.80 fixes search filtering in the reaction-role emoji picker.

- hides emoji buttons that do not match the search query

---
# Sana-Chan Version 4.4.79 Experimental

Version 4.4.79 adds editing for existing reaction-role panels.

- loads existing title, description, selection mode, display style, emoji, and role choices into the dashboard form
- updates the existing Discord message and replaces its stored role mappings when saved
- keeps dashboard deletion tied to deleting the Discord message before removing the panel record

---
# Sana-Chan Version 4.4.78 Experimental

Version 4.4.78 lets moderators choose how reaction-role options appear.

- retains emoji reactions as the default display
- adds labeled role buttons and a role dropdown menu
- applies or toggles selected roles through Discord interactions

---
# Sana-Chan Version 4.4.77 Experimental

Version 4.4.77 simplifies reaction-role panel creation.

- starts with one emoji and role option
- adds further option rows with the New button, up to 20

---
# Sana-Chan Version 4.4.76 Experimental

Version 4.4.76 keeps the reaction-role emoji picker open while scrolling its emoji list.

- ignores scroll events originating inside the picker while still closing it on page scroll

---
# Sana-Chan Version 4.4.75 Experimental

Version 4.4.75 fixes selecting an emoji from the reaction-role picker.

- targets the Unicode input field by its class so emoji selection completes and closes the menu

---
# Sana-Chan Version 4.4.74 Experimental

Version 4.4.74 makes the reaction-role emoji picker fit its visible content.

- shrinks the menu when emoji sections are collapsed
- keeps a maximum height and scrolling list when sections are expanded

---
# Sana-Chan Version 4.4.73 Experimental

Version 4.4.73 improves the reaction-role emoji picker layout.

- keeps search visible above the independently scrolling emoji list
- groups Discord default emojis and server emojis into collapsible sections

---
# Sana-Chan Version 4.4.72 Experimental

Version 4.4.72 fixes the reaction-role emoji picker closing immediately when opened.

- prevents focusing the emoji search field from scrolling the page and closing the picker

---
# Sana-Chan Version 4.4.71 Experimental

Version 4.4.71 fixes the reaction-role emoji picker covering the dashboard.

- removes the full-screen click-away overlay
- closes the picker from a document click outside the menu while leaving the page visible

---
# Sana-Chan Version 4.4.70 Experimental

Version 4.4.70 closes the emoji picker on outside click and includes Discord's Unicode emoji catalog.

- lists searchable standard Unicode emoji together with the server's custom emoji
- displays Unicode emoji as colorful glyphs and custom server emoji as their image files
- closes the picker with a click outside, the close backdrop, or Escape

---
# Sana-Chan Version 4.4.69 Experimental

Version 4.4.69 displays server emoji images in the reaction-role emoji picker.

- replaces the browser text-only emoji menu with an image-backed searchable picker
- shows each emoji image beside its name and previews the chosen emoji
- retains Unicode emoji entry and selection validation

---
# Sana-Chan Version 4.4.68 Experimental

Version 4.4.68 lets moderators choose custom server emojis for reaction-role options.

- loads the selected server's custom emoji from Discord for each panel form
- previews the selected emoji and labels animated emoji entries
- validates that selected custom emoji belong to that server; Unicode emoji remain supported

---
# Sana-Chan Version 4.4.67 Experimental

Version 4.4.67 adds Reaction Roles directly to the Moderator sidebar navigation.

- displays a dedicated Reaction Roles item alongside Moderator Workspace and Game Library
- links moderators directly to reaction-role panel management

---
# Sana-Chan Version 4.4.66 Experimental

Version 4.4.66 adds a direct Reaction Roles entry to the Moderator navigation.

- makes reaction-role panel creation visible without first opening Moderator Workspace
- retains the workspace shortcut and existing role safety checks

---
# Sana-Chan Version 4.4.65 Experimental

Version 4.4.65 adds dashboard-managed reaction-role panels to Sana.

- lets moderators create multi-select or single-choice role panels from the Moderator workspace
- supports Unicode and custom emoji, with up to 20 role options per panel
- grants roles when members react and removes them when reactions are removed
- validates role hierarchy and blocks self-assignment of roles with privileged permissions
- includes reaction-role modules in server mirrors and installation/update packages

---
# Sana-Chan Version 4.4.64 Experimental

Version 4.4.64 makes Discord submission permission failures identify the destination channel and the permissions needed to repost media.

- reports which configured category or approval channel rejected a media post with Discord error 50013
- lists View Channel, Send Messages, and Attach Files as the destination permissions to verify
- keeps the original submission cleanup warning separate from a failed repost
- makes the same fix available through `sana-update latest-experimental`

---

# Sana-Chan Version 4.4.63 Experimental

Version 4.4.63 includes the Game Library range-selection update and refreshes the official app dependency lock to use patched `brace-expansion` 5.0.12.

- supports individual IDs, comma-separated lists, and inclusive ranges such as `301-486`
- queues all selected IDs when Bulk Schedule question count is `0`
- clears the high-severity dependency advisory raised during the 4.4.62 tag build
- passes the app dependency audit and production app build

---

# Sana-Chan Version 4.4.62 Experimental

Version 4.4.62 adds bulk Game Library item selection to guessing-game starts and schedules.

- enter one ID (`301`), an inclusive range (`301-486`), or a mixed comma-separated selection (`301,305,320-350`)
- **Start Library Game** chooses an eligible item only from the selected IDs
- **Schedule Game** chooses and saves one eligible item from the selected IDs
- **Bulk Schedule** assigns the selected IDs in order; a question count of `0` queues every selected ID
- duplicate IDs are removed, selections are limited to 500 items, and invalid or unavailable items are reported
- automatic selection with `0` remains available and still follows category, reuse, and random-order settings

---

# Sana-Chan Version 4.4.61 Experimental

Version 4.4.61 hardens the complete Discord and website submission lifecycle.

- stale pending submissions now delete their Discord approval message before database and media cleanup
- failed Discord deletion preserves the submission for a safe retry and sends an admin notification
- submission removal and rejection clean dependent fingerprint and report records
- dashboard status, quarantine, and deletion actions enforce per-server administrator scope
- pending approvals can no longer be published directly from the website without the Discord approval flow
- simultaneous moderator approval or rejection actions are resolved without leaving duplicate reposts
- Discord votes use conflict-safe updates so simultaneous votes do not overwrite voter data
- category names are constrained to filesystem-safe values and same-name attachments receive unique stored filenames
- six focused lifecycle tests cover cleanup, deletion, authorization, and path safety

---

# Sana-Chan Version 4.4.60 Experimental

Version 4.4.60 separates MyAnimeList and AniList profile data completely.

- MAL and AniList now have independent saved snapshots, so syncing one cannot overwrite the other.
- **View MAL Details** and **View AniList Details** open dedicated provider views.
- Each provider is split into Anime and Manga subsections.
- Favorites, Watching or Reading, Finished, Planned, and On Hold show at most five titles each.
- Explicit provider favorites are retained independently instead of being mixed with completed titles.
- Database schema 33 adds the provider snapshot fields automatically.

## Profile Rendering And Doctor

- replaces the missing `safe_json_loads` call that caused every saved anime profile to fail with a `NameError`
- validates and limits stored anime and manga preview-image URLs before displaying them
- supports reading profiles created with older database schemas while migrations catch up
- promotes Doctor to a dedicated visible button in Setup
- adds a direct Run Doctor button to the anime-profile view for admins
- checks anime-profile storage and MAL/AniList columns during Doctor diagnostics
- adds regression coverage for Doctor visibility, the direct Doctor shortcut, safe image parsing, and legacy profile rendering

---

# Sana-Chan Version 4.4.56 Experimental

Version 4.4.56 restores reliable anime-profile viewing from the guided Discord `/sana` menu.

## Anime Profile Interaction Fix

- acknowledges member and self-profile selections before Discord's interaction deadline
- moves profile database lookups off the bot event loop and bounds them with a 20-second timeout
- shows a useful retry and Doctor message if a profile lookup fails
- extends the anime-profile picker lifetime from 5 minutes to 15 minutes
- adds regression coverage for acknowledgement order, background lookup, timeout handling, and view lifetime

---

# Sana-Chan Version 4.4.55 Experimental

Version 4.4.55 makes `https://sanachan.bot.nu` the canonical public website.

## Domain And OAuth

- updates bot, dashboard, Docker, and one-line installer defaults to the new HTTPS domain
- uses `https://sanachan.bot.nu/account/mal/callback` for MyAnimeList account connections
- uses `https://sanachan.bot.nu/account/anilist/callback` for AniList account connections
- updates deployment, certificate, monitoring, restore, and mobile-listing documentation
- preserves explicit environment overrides and legacy-origin compatibility for existing installations

---

# Sana-Chan Version 4.4.54 Experimental

Version 4.4.54 adds authenticated AniList importing and portable list export.

## AniList Account Connection

- adds AniList OAuth 2.0 authorization-code login with state validation
- encrypts long-lived AniList access tokens at rest and clearly handles expiry without refresh tokens
- imports authenticated Anime and Manga lists, including custom-list-only entries without duplicates
- syncs profile highlights, active lists, profile links, and preview images to every authorized Discord server
- adds account-page Sync, JSON Export, and Disconnect controls plus a Discord `/sana` connection button
- exports complete authenticated AniList list data as a portable JSON backup without exposing OAuth tokens

## Deployment And Safety

- advances the database schema to version 31 for isolated AniList connection records and AniList profile URLs
- adds installer, Docker, environment, doctor, hosting, and server-move coverage
- adds focused OAuth, encryption, deduplication, export, schema, route, and Discord-link tests

---

# Sana-Chan Version 4.4.53 Experimental

Version 4.4.53 restores MyAnimeList importing as a secure authenticated account connection.

## MyAnimeList Account Connection

- adds MyAnimeList OAuth 2.0 authorization with state validation and MAL-compatible PKCE
- imports only the signed-in user's `@me` Anime and Manga lists instead of accepting another person's public username
- encrypts access and refresh tokens at rest with the stable dashboard secret
- refreshes expired access tokens and provides account-page Sync and Disconnect controls
- syncs profile highlights, active lists, profile links, and preview images to every authorized Discord server
- adds a Connect MyAnimeList Account button to the guided `/sana` Anime Profile flow
- retains the existing XML export upload as an offline fallback

## Setup And Safety

- advances the database schema to version 30 for isolated MAL connection records
- adds installer, Docker, environment, doctor, callback, and server-move documentation
- adds focused tests for token encryption, PKCE authorization, authenticated list summaries, schema creation, account UI, and Discord linking

---

# Sana-Chan Version 4.4.52 Experimental

Version 4.4.52 makes legacy dashboard-access migration portable across SQLite and PostgreSQL.

## Database Compatibility

- replaces the SQLite-only JSON table function in the access backfill with validated application-level JSON parsing
- preserves legacy server scopes and bot-owner role promotion on both supported database engines
- skips malformed legacy scope values safely and adds a focused migration regression test
- restores the PostgreSQL integration gate for the verified one-line installer release

---

# Sana-Chan Version 4.4.51 Experimental

Version 4.4.51 adds a verified one-line Linux installation path for fresh hosts and server moves.

## One-Line Server Installation

- adds the public `sana-install` bootstrap for a single copy-and-paste install command
- downloads the complete installer to a temporary file so token and password prompts remain interactive
- verifies the published Linux installer against its SHA-256 sidecar before execution
- automatically selects the Ubuntu account when available or the current Linux account otherwise
- chooses the matching home-directory installation path while still supporting environment overrides
- preserves existing configuration, database, media, backups, and environment files during reinstall or migration
- validates the bootstrap, checksum, line endings, packaging, and release assets in CI

---

# Sana-Chan Version 4.4.50 Experimental

Version 4.4.50 makes complete website access explicit and safely assignable from user management.

## Full Site Access

- renames the highest website role to Full Site Access while preserving its proven internal permission behavior
- adds a prominent one-click grant action with confirmation on the Users page
- gives recipients access to every server, setting, user-management area, release tool, maintenance control, privacy tool, and global operation
- adds clear warnings explaining the authority being granted and retains audit logging for every role change
- keeps the protected primary owner recovery behavior intact

---

# Sana-Chan Version 4.4.49 Experimental

Version 4.4.49 adds a professional operations, integration, support, and privacy layer across the bot and website.

## Reliable Operations And Delivery

- adds protected staging and production promotion with exact-commit artifacts, health verification, and rollback hooks
- adds public service status, recovery validation, service metrics, and documented SLO and incident procedures
- adds a durable webhook outbox with HMAC signatures, idempotency keys, bounded exponential retries, replay controls, secret rotation, and automatic endpoint protection
- advances the database schema to version 29

## Professional Website Experience

- adds an accessible shared design system with keyboard focus, responsive tables, status treatments, and reduced-motion support
- adds a signed-in notification inbox, self-service privacy export and deletion requests, support tickets, and moderation appeals
- adds moderator case assignment and resolution tools plus bot-owner recovery validation
- adds live OpenAPI documentation and Playwright browser coverage for desktop and mobile layouts

## Documentation And Maintainability

- extracts reusable notification, webhook, metrics, privacy, and API helpers into a dedicated service module
- adds production operations, webhook integration, privacy, and support runbooks
- includes all new modules, styles, tests, and documentation in Linux and Windows installer payloads

---

# Sana-Chan Version 4.4.48 Experimental

Version 4.4.48 completes the community participation, safety, integration, and operations upgrade.

## Community Participation

- adds signed-in website quote voting with toggle behavior and self-vote prevention
- records Discord daily-quote reactions and uses community score plus posting freshness for future selections
- adds `/mysubmissions` for private Discord status summaries and a link to the full account portal
- lets owners edit or withdraw pending quotes, events, meetups, and media records while retaining immutable revision history

## Safety And Media Privacy

- screens public quote, event, and meetup text for invite links, executable downloads, link bursts, and repetition
- quarantines flagged items for human review and shows explainable findings to moderators
- strips EXIF and other metadata from supported static image uploads while preserving orientation

## APIs, Webhooks, And Operations

- adds public read-only v1 APIs for approved quotes, events, and meetups on explicitly public servers
- adds a bot-owner webhook registry, HMAC signing, SSRF protections, and delivery audit storage
- adds a consolidated operations dashboard for queues, safety flags, notification/webhook failures, scheduler leases, storage, and backup freshness
- advances the database schema to version 28

---

# Sana-Chan Version 4.4.47 Experimental

Version 4.4.47 adds account-controlled notifications, a unified submission history, and safe delivery recovery.

## Account Notifications

- adds 30-minute, single-use email verification links
- adds per-account email and Discord DM notification preferences
- requires verified, opted-in email addresses before sending submission updates
- applies preferences to quote, event, meetup, submitter, and staff notifications

## My Submissions

- upgrades My Submissions into a signed-in private portal
- combines media, quotes, events, and meetups in one chronological view
- shows moderation status and reviewer notes while preserving server visibility rules

## Delivery Recovery

- adds admin-only retry buttons for failed Discord and email notifications
- saves the bounded payload needed for a retry and caps each retry chain at three attempts
- records retry ancestry, attempt count, and final delivery result

---

# Sana-Chan Version 4.4.46 Experimental

Version 4.4.46 adds opt-in private delivery updates for community quotes.

## Quote Notifications

- sends a private Discord DM when a Discord-linked quote is submitted, approved, or rejected
- lets website submitters optionally provide an email address for private submission and review-status updates
- includes the quote, speaker, review notes, and secure status-page link in those updates
- records Discord DM outcomes and email delivery results for operational troubleshooting
- documents optional SMTP provider settings in both environment templates and the Ubuntu installer

---

# Sana-Chan Version 4.4.45 Experimental

Version 4.4.45 is a security, reliability, moderation, and quality hardening release.

## Security And Abuse Protection

- removes the built-in `ImTheBestAdmin` URL key and makes account login the primary admin path
- keeps `SDAC_ADMIN_KEY` only as optional temporary compatibility access
- adds persistent hashed-IP rate limiting and optional Cloudflare Turnstile to public Events, Meetups, and Quotes forms
- resolves all currently reported npm vulnerabilities and adds blocking Python/npm security audits plus Dependabot

## Quotes And User Feedback

- adds full website quote moderation with edit, approve, reject, delete, and post-now controls
- adds quote category, source, context, normalized duplicate detection, and fair least-recently-posted rotation
- lets signed-in submitters track pending, approved, and rejected quote status privately
- adds quote backlog, outcome, daily-post, and median-review-time analytics

## Scheduler, Notifications, And Releases

- adds database-backed scheduler leases for daily quotes, weekly highlights, scheduled games, monthly jobs, and release checks
- adds bounded exponential retry for safe release polling
- records notification delivery success, failure, and Discord message IDs in the Notification Center
- adds real PostgreSQL migration coverage in CI and fixes PostgreSQL insert IDs for community tables
- adds prebuilt-installer reuse to avoid dirty post-release rebuilds

## Maintainability And Accessibility

- extracts shared quote validation, deduplication, and formatting into a reusable service module
- adds keyboard focus indicators, live form feedback, responsive moderation tables, and public mobile layout checks

---

# Sana-Chan Version 4.4.27 Experimental

Version 4.4.27 moves approved community listings above the submission forms.

## Events And Meetups Layout

- shows approved Events and Meetups immediately after the filters
- moves the public submission form below the approved listings
- keeps the empty-state link pointing down to the submission form

---

# Sana-Chan Version 4.4.26 Experimental

Version 4.4.26 polishes the Events and Meetups public submission pages.

## Community Page Readability

- rewrites Events and Meetups helper text so each page has a clearer purpose
- changes the submission form to a single-column layout with more breathing room
- softens field labels and darkens placeholder text for better readability
- keeps the release scripts from warning about the old app folder after the Sana app rename

---
# Sana-Chan Version 4.4.25 Experimental

Version 4.4.25 updates the Android app target API for Google Play compliance.

## Android Target API

- raises the Android target SDK from API 35 to API 36 while keeping compile SDK 36
- bumps the app shell and Android build metadata to 4.4.25 / versionCode 44025
- rebuilds the APK/AAB assets for Play Console testing and direct app testing

---
# Sana-Chan Version 4.4.24 Experimental

Version 4.4.24 completes the Sana app folder move safely after the app-readiness release.

## App Packaging Fix

- finishes staging the tracked Android/Capacitor app files under `apps/sana-official-app`
- updates ignore rules so app `node_modules`, generated `dist`, local icons, and signing files stay out of git after the folder rename
- changes release scripts to stage the app move without walking generated dependency/build folders
- bumps app shell and Android build metadata to 4.4.24 / versionCode 44024

---

# Sana-Chan Version 4.4.23 Experimental

Version 4.4.23 prepares the Android app for the next app build with Sana-only app identity, current version metadata, and app-readiness checks.

## App Readiness

- renames the app source folder to `apps/sana-official-app` and updates packaging, workflow, and docs to use the Sana path
- bumps the app shell and Android build metadata to 4.4.23 / versionCode 44023
- defaults the app shell to `https://sanachan.bot.nu` and removes app-facing SDAC env fallbacks
- keeps dashboard navigation inside the app shell by default while Discord login and external links open intentionally in the browser
- adds app-readiness regression coverage for app identity, backend URL, version alignment, release staging, and shell navigation

---

# Sana-Chan Version 4.4.22 Experimental

Version 4.4.22 adds a broad pre-live polish pass across Events, Meetups, dashboard status, `/sana`, and server diagnostics.

## Live Polish

- adds Events/Meetups tags, date filters, featured listings, report links, and clearer empty states
- adds moderation reason presets and featured toggles for community submissions
- adds a sidebar health badge for Healthy, Needs Setup, and OAuth Issue states
- adds `/sana` Refresh and Open In Browser buttons for easier mobile recovery
- adds public dashboard health checks to `sana-doctor`

---
# Sana-Chan Version 4.4.21 Experimental

Version 4.4.21 simplifies the `/sana` Events menu buttons.

## Discord Menu

- changes `/sana -> Events` to show only `Create/View Events` and `Create/View Meetups`
- keeps each button pointed at the website page where users can browse approved posts or submit a new one

---
# Sana-Chan Version 4.4.20 Experimental

Version 4.4.20 fixes dashboard role hierarchy and ensures Admin accounts inherit Moderator navigation.

## Access Control

- sets the dashboard hierarchy to User < Trusted User < Moderator < Admin < Server Owner < Bot Owner
- keeps Moderator sidebar sections visible for Admin accounts even when a selected server row is lower access
- adds regression coverage for role ordering and Admin-to-Moderator sidebar inheritance

---
# Sana-Chan Version 4.4.19 Experimental

Version 4.4.19 adds Events and Meetups to the main user navigation and the guided `/sana` Discord menu.

## Community Navigation

- adds Events and Meetups links under the authenticated User sidebar section
- adds `/sana -> Events` with View Events, View Meetups, Submit Event, and Submit Meetup actions
- uses website link buttons for event and meetup actions so users can browse or submit from Discord without adding more public slash commands

---
# Sana-Chan Version 4.4.18 Experimental

Version 4.4.18 makes Events and Meetups explicit website categories and rounds shared table containers across dashboard pages.

## Community Pages

- stores public Event submissions with the `Events` category
- stores public Meetup submissions with the `Meetups` category
- backfills existing community submissions so admins see category names instead of internal types
- shows the category on approved Event and Meetup cards and in the moderator review table

## Dashboard Polish

- rounds shared table containers and table header/footer corners across sidebar-rendered pages
- keeps table overflow contained so item boxes no longer show square header edges

---
# Sana-Chan Version 4.4.17 Experimental

Version 4.4.17 makes the Events and Meetups regression coverage part of the release package.

## Release Checks

- includes dashboard page sweep coverage for `/events`, `/meetups`, and `/admin/community-submissions`
- includes public sidebar endpoint validation in the release-staged tests
- updates experimental and official release scripts so these route tests are not left local-only

---
# Sana-Chan Version 4.4.16 Experimental

Version 4.4.16 adds public Events and Meetups pages with admin approval before community submissions become visible.

## Community Pages

- adds `/events` for community-promoted conventions, clubs, watch parties, tournaments, and similar events
- adds `/meetups` for individual-hosted or partner-community meetup submissions
- keeps submitted events and meetups pending until a moderator approves them
- adds a moderator Events / Meetups review page for approve, reject, and delete actions
- adds Events and Meetups to the public sidebar and dashboard page sweep coverage
- fixes the scheduled-games dashboard helper so it no longer references an undefined date parser

---
# Sana-Chan Version 4.4.15 Experimental

Version 4.4.15 fixes `/guess` and other cooldown-protected commands that could fail before Discord received a response.

## Guessing Games

- fixes the wrong-guess cooldown logging insert so incorrect guesses respond properly
- fixes shared rate-limit and moderation logging inserts with matching SQL placeholders
- adds regression coverage for event logging placeholder counts

---
# Sana-Chan Version 4.4.14 Experimental

Version 4.4.14 restores the missing bulk schedule start-time prompt while keeping the new `DD:HH:MM` repeat cadence format.

## Guessing Games

- adds `Start when?` back to the bulk schedule modal
- keeps repeat cadence as a single `DD:HH:MM` field
- schedules the first bulk question at the requested start time, then repeats from there
- shows the first scheduled question time in the confirmation message

---
# Sana-Chan Version 4.4.13 Experimental

Version 4.4.13 fixes bulk scheduled guessing cadence entry by replacing the minutes/hours/days unit picker with a single `DD:HH:MM` duration field.

## Guessing Games

- removes the broken bulk schedule cadence unit dropdown
- changes bulk schedule cadence entry to `DD:HH:MM`, such as `00:00:30`, `00:03:00`, or `07:00:00`
- validates days, hours, and minutes before scheduling games
- shows the saved cadence back to admins in `DD:HH:MM` format

---# Sana-Chan Version 4.4.12 Experimental

Version 4.4.12 adds the MyAnimeList export page link to the XML import flow.

## Anime Profiles

- shows users where to export their MyAnimeList XML file before importing
- adds `https://myanimelist.net/panel.php?go=export` to the guided `/sana` Anime Profile import text
- repeats the export link when Sana waits for the uploaded `.xml` file

---# Sana-Chan Version 4.4.11 Experimental

Version 4.4.11 removes unsafe MyAnimeList username import and expands XML profile imports with profile links and previews.

## Anime Profiles

- removes the guided and compatibility username import path so users cannot import someone else''s public MyAnimeList account
- keeps MyAnimeList import XML-only through `/sana` -> Anime Profile -> Import MyAnimeList
- stores the MyAnimeList profile URL from the XML export when the export includes a username
- stores and displays the first few anime and manga preview image URLs when the XML export includes image fields
- adds profile links to the import confirmation and saved profile display

---# Sana-Chan Version 4.4.10 Experimental

Version 4.4.10 stops temporary MyAnimeList/Jikan 504 errors from blocking username imports.

## Anime Profiles

- lets username imports finish even when the public MAL/Jikan list service returns temporary 504 errors for every section
- keeps true private/missing MyAnimeList profiles as a clear not-found error
- preserves the XML file import path as the recommended complete import when public MAL data is unavailable

---# Sana-Chan Version 4.4.9 Experimental

Version 4.4.9 makes MyAnimeList XML import use real `.xml` file uploads and makes username import more resilient when the public MAL/Jikan service has temporary 504 errors.

## Anime Profiles

- changes `/sana` -> Anime Profile -> Import MyAnimeList -> Import XML to wait for a `.xml` attachment instead of pasted XML text
- imports uploaded MAL XML files into separate Anime and Manga profile sections
- removes the uploaded XML message after import when Discord permissions allow it
- lets username imports continue when one public MAL/Jikan subsection returns a temporary upstream error
- shows a friendly fallback message when username import is fully unavailable and recommends XML file import

---
# Sana-Chan Version 4.4.8 Experimental

Version 4.4.8 moves MyAnimeList import into the guided `/sana` Anime Profile flow and splits profiles into Anime and Manga sections.

## Anime Profiles

- changes `/sana` -> Anime Profile -> Import MyAnimeList to open guided import buttons instead of pointing at a hidden command
- adds public MyAnimeList username import for both anime and manga lists
- adds MAL XML export paste import support
- stores manga favorites and manga reading separately from anime favorites and watching
- updates profile viewing to display separate Anime and Manga sections

---
# Sana-Chan Version 4.4.7 Experimental

Version 4.4.7 makes Anime Profile viewing work from the guided `/sana` menu instead of pointing users at a hidden command.

## Anime Profiles

- changes `/sana` -> Anime Profile -> View Profile to open a member picker
- adds a View My Profile button for the current user
- reuses the same saved profile display as the compatibility command
- removes the hidden `/animeprofileview` instruction from the `/sana` Anime Profile menu text

---
# Sana-Chan Version 4.4.6 Experimental

Version 4.4.6 reworks scheduled guessing hint timing so admins can choose whether automatic hints should compress to fit the schedule.

## Scheduled Guessing

- adds an Auto-scale Hints / Normal Hint Timing toggle to `/sana` scheduled game setup
- adds the same toggle to bulk schedule after the cadence unit is selected
- stores the hint timing choice per scheduled game
- scales hint intervals against the next scheduled question, or against auto-close time when no next question exists
- keeps legacy `/schedulegame` compatible with a `scale_hint_timing` option

---
# Sana-Chan Version 4.4.5 Experimental

Version 4.4.5 fixes the `/sana` Admin Games menu metadata for the saved guessing channel action.

## Admin Games

- adds the missing Set Guessing Channel detail text used by release readiness checks
- keeps the saved guessing channel available from `/sana` -> Games

---
# Sana-Chan Version 4.4.4 Experimental

Version 4.4.4 adds a saved guessing-game channel control to `/sana`.

## Admin Games

- adds `/sana` -> Games -> Set Guessing Channel
- stores the default guessing-game channel per server
- offers the saved channel when starting, scheduling, or bulk scheduling library games
- shows the configured guessing channel in server settings output

---
# Sana-Chan Version 4.4.3 Experimental

Version 4.4.3 improves setup dropdown reliability for servers with many roles.

## Setup Role Fix

- adds a `/sana` -> Setup -> Admin Role action that accepts a role mention, exact role name, or role ID
- keeps the setup wizard role picker, but no longer depends on Discord showing every role in the native dropdown
- updates visible admin-role setup wording from SDAC to Sana-Chan
- keeps dashboard HTML dropdown options styled dark with readable text

---

# Sana-Chan Version 4.4.2 Experimental

Version 4.4.2 fixes the `/sana` setup wizard submission-channel picker and adds a direct Website button to the `/sana` hub.

## Fixes

- fixes `/sana` -> Setup -> Open Setup Wizard -> choose submission channel by deferring the interaction before posting channel instructions
- resolves selected setup channels through the same safe text-channel helper used by other guided flows
- adds a `/sana` Website button that opens `https://sanachan.bot.nu` by default
- keeps the setup wizard response updated after the submission-channel explanation message is posted

---

# Sana-Chan Version 4.4.1 Experimental

Version 4.4.1 adds guided admin submission controls to `/sana` so server admins can configure submissions without using hidden slash commands.

## Submission Admin Flow

- adds a `/sana` admin Submissions section
- lets admins pick the `/submit` channel from a Discord channel selector
- posts the submission-channel instructions after the submit channel is selected
- lets admins create or update repost categories by choosing a destination channel and entering a category name
- lets admins open or pause submissions from the guided panel
- cleans the experimental release helper asset list to avoid duplicate uploaded release assets

---

# Sana-Chan Version 4.4.0 Official

Version 4.4.0 promotes the current Sana-Chan experimental line to a live official release for production servers.

## Live Release Focus

- promotes the stable dashboard, bot, installer, updater, and service rename work from the 4.3.x experimental builds
- includes the improved Sana updater with accurate installed-version reporting and post-update health retries
- includes dashboard moderation polish, removal reason defaults, submission-channel cleanup, and admin settings fixes
- keeps live Linux update commands on `sana-update` / `sanachan-update` and Sana service names
- publishes fresh Linux, Windows, Android, updater, systemd, and Nginx release assets

---
# Sana-Chan Version 4.3.52 Experimental

Version 4.3.52 makes update summaries report the installed Sana-Chan version even when GitHub release metadata cannot be read on the server.

## Updater Version Reporting

- reads the installed `RELEASE.md` after systemd and Docker updates to fill in the resolved version
- keeps tag-based version resolution for direct `version-x.y.z` updates
- prevents successful `latest-experimental` updates from ending with `Resolved version: unknown` when the installed files include a version

---
# Sana-Chan Version 4.3.51 Experimental

Version 4.3.51 fixes a dashboard settings save error and makes post-update health checks less brittle during service restarts.

## Dashboard Settings And Health Checks

- fixes `/admin/settings` account save actions that could fail with `config_data` referenced before assignment
- lets updater health URL checks retry briefly so Gunicorn startup timing does not falsely fail a successful update
- keeps root and server updater scripts aligned for one-installer deployments

---
# Sana-Chan Version 4.3.50 Experimental

Version 4.3.50 makes dashboard removal controls easier to use at a glance.

## Removal Reason Defaults

- preselects `Server policy` in removal reason dropdowns instead of leaving the control looking empty
- puts the most common removal reasons first, including duplicate submissions, wrong category, broken media, off topic, and spam
- keeps the gallery and moderator review queue removal controls consistent

---
# Sana-Chan Version 4.3.49 Experimental

Version 4.3.49 keeps configured submission channels clean and explains the workflow when admins choose the channel.

## Submission Channel Hygiene

- posts a Sana-Chan submission-channel instruction message when `/setsubmit` or the setup wizard selects the submit channel
- replaces the prior instruction message instead of stacking duplicates when the channel is changed
- removes non-`/submit` messages from the configured submission channel while preserving active guided upload messages
- keeps clearing the submit channel from leaving an outdated instruction message behind

---
# Sana-Chan Version 4.3.48 Experimental

Version 4.3.48 prevents fresh install/update flows from steering operators toward the wrong owner account name.

## Owner Account Setup

- changes the initial dashboard owner default from owner to aytae
- updates dashboard reset guidance to use --role owner, which is the valid CLI role for Bot Owner access
- removes an old installer message that still said SDAC during Sana-Chan setup

---# Sana-Chan Version 4.3.47 Experimental

Version 4.3.47 makes dashboard authentication easier to find from Discord.

## Discord Auth Access

- adds an Authenticate link button to /sana that opens the dashboard account login/authentication page
- keeps GitHub and Wiki links available beside the new account link

---# Sana-Chan Version 4.3.46 Experimental

Version 4.3.46 improves migration from old SDAC service/env files on rebuilt servers.

## Service Migration

- copies missing values from /etc/sdac-bot/sdac.env into /etc/sana-bot/sana.env, including DISCORD_TOKEN and Discord OAuth settings
- keeps old SDAC_* aliases populated while adding matching SANA_* values where possible
- adds an syncio.to_thread compatibility fallback for Python runtimes older than 3.9

---# Sana-Chan Version 4.3.45 Experimental

Version 4.3.45 fixes bot startup on older Python runtimes where zoneinfo is not built in.

## Bot Startup

- falls back to ackports.zoneinfo when the standard library zoneinfo module is unavailable
- installs timezone fallback dependencies through requirements so older Ubuntu environments can run the bot
- keeps the server mirror aligned for one-installer deployments

---# Sana-Chan Version 4.3.44 Experimental

Version 4.3.44 publishes the OAuth fix with a clean experimental asset set.

## Release Packaging

- includes the mirrored server env example in release commits
- removes duplicate root/server service template uploads so GitHub release asset uploads complete cleanly
- republishes the Sana OAuth env alias fix through the Linux installer and updater assets

---# Sana-Chan Version 4.3.43 Experimental

Version 4.3.43 fixes Discord OAuth setup for the new sanachan.bot.nu deployment path.

## Discord OAuth

- accepts SANA_DISCORD_CLIENT_ID, SANA_DISCORD_CLIENT_SECRET, and SANA_OAUTH_REDIRECT_URI while keeping old env names as fallbacks
- updates dashboard setup/checklist guidance to show the Sana OAuth variable names
- adds Sana OAuth variables to the env examples
- fixes experimental release packaging so current Sana service/nginx assets are uploaded

---
# Sana-Chan Version 4.3.42 Experimental

Version 4.3.42 finishes the installer/service rename from SDAC to Sana-Chan for new Linux installs and updates.

## Sana Service Names

- installs `sana-bot.service` and `sana-dashboard.service` instead of `sdac-bot.service` and `sdac-dashboard.service`
- disables and removes old `sdac-*` unit files during install/update migration
- renames deployment templates to `sana-*`, including systemd, journald, and Nginx templates
- moves default env/update files to `/etc/sana-bot/sana.env` and `/etc/sana-bot/update.env`
- updates health checks, rollback, installer output, and update summaries to show Sana service commands
- keeps old `SDAC_*` environment variables as fallback aliases so existing installs can still update cleanly

---
# Sana-Chan Version 4.3.40 Experimental

Version 4.3.40 fixes fresh-install dashboard owner creation when the audit table has not been created yet.

## Admin Login Recovery

- adds `admin_audit_log` to the shared database migrations so CLI tools, bot startup, and dashboard startup agree on the schema
- makes `scripts/reset_admin_login.py` create the audit table before writing its audit record
- verifies dashboard account reset against a brand-new SQLite database
- includes reset-admin and database migration files in experimental and official release packaging

---
# Sana-Chan Version 4.3.39 Experimental

Version 4.3.39 finishes the cross-distro installer cleanup by making backup prerequisite helpers part of the release workflow.

## Release Packaging

- includes the package-manager-aware backup prerequisite helper in experimental and official release commits
- keeps backup setup aligned with the main installer on Debian/Ubuntu, Oracle/RHEL/Fedora-style, Alpine, and Arch-style hosts

---
# Sana-Chan Version 4.3.38 Experimental

Version 4.3.38 makes the Linux installer choose system packages by detected package manager instead of assuming every host is Ubuntu.

## Cross-Distro Installer Bootstrap

- detects `apt-get`, `dnf`, `yum`, `apk`, or `pacman` before installing OS prerequisites
- installs matching dependency names for Debian/Ubuntu, Oracle/RHEL/Fedora-style, Alpine, and Arch-style hosts
- keeps `SDAC_SKIP_APT=1` working while adding the clearer `SDAC_SKIP_PACKAGES=1` override
- updates the backup prerequisite helper to use the same package-manager-aware approach

---
# Sana-Chan Version 4.3.37 Experimental

Version 4.3.37 makes the Linux installer bootstrap a clean Ubuntu/Oracle host instead of assuming required libraries are already present.

## One-Installer Bootstrap

- installs required Ubuntu runtime packages automatically, including Python venv/pip/dev headers, build tools, PostgreSQL client libraries, Pillow image libraries, archive tools for zip/7z/rar/tar handling, ffmpeg, nginx, certbot, jq, rsync, and port-inspection tools
- applies the same dependency bootstrap to both the extracted `scripts/install_ubuntu.sh` flow and the generated one-file `Sana-Chan-Linux-Installer.sh`
- adds `SDAC_SKIP_APT=1` for advanced installs that intentionally manage OS packages separately

---
# Sana-Chan Version 4.3.36 Experimental

Version 4.3.36 fixes the 4.3.35 release-note ordering so latest-experimental shows only the current Oracle restore notes at the top.

## Release Note Cleanup

- rebuilds the release notes from the clean 4.3.34 history
- places the Oracle restore/domain compatibility notes in one 4.3.35 entry instead of repeating them under older updates
- keeps release readiness parsing pointed at the newest experimental version

---

# Sana-Chan Version 4.3.35 Experimental

Version 4.3.35 prepares Sana-Chan for restoring the Oracle Cloud production server and stable public domains.

## Oracle Restore And Domains

- recognizes `SANA_PUBLIC_URL`, `SANA_DASHBOARD_URL`, and `SANA_DOMAIN` anywhere OAuth, app login, bot links, Docker, or Ubuntu install scripts need the public dashboard address
- keeps legacy `SDAC_*` public URL variables working while preferring the Sana names for new server restores
- adds `freethefishies.us.to` and `sanachan.bot.nu` to the app/dashboard trusted public origins
- defaults new Ubuntu installs toward the Oracle production label and `https://freethefishies.us.to`
- documents the Oracle restore environment values and Discord OAuth callback in `ORACLE_RESTORE.md`

---
# Sana-Chan Version 4.3.34 Experimental

Version 4.3.34 fixes Discord OAuth redirects behind Cloudflare quick tunnels and other reverse proxies.

## Discord OAuth Fix

- account Discord login now sends Discord the configured public callback URL instead of Flask's internal request scheme
- OAuth code exchange now uses the same public callback URL that was sent to Discord
- added regression coverage to prevent `http://*.trycloudflare.com/account/oauth/callback` redirect URIs from returning

## Release Notes

- This is an experimental update. After updating, use OAuth Diagnostics to copy the exact HTTPS callback URL into Discord Developer Portal.
# Sana-Chan Version 4.3.33 Experimental

Version 4.3.33 completes the Docker updater source and release pipeline fix.

## Updater Source Fix

- committed the Docker/Git updater source changes into the repository, not only the generated release assets
- added app-directory detection for updater scripts run from a checked-out repo under `scripts/`
- updated experimental and official release tooling so updater source scripts are staged in future releases
- expanded backend readiness tests to verify updater source staging and Docker checkout detection

## Release Notes

- This is an experimental update. Docker VM installs should run `git pull` once, then use `bash scripts/update_from_github.sh latest-experimental` from the repo checkout.
# Sana-Chan Version 4.3.32 Experimental

Version 4.3.32 fixes updates for Docker/Git VM installs.

## Docker Update Fix

- updated `scripts/update_from_github.sh` so a repo checkout with `docker-compose.yml` updates in place with `git fetch`, `git checkout`, and `docker compose up -d --build dashboard bot`
- added automatic app directory detection when the updater is run from a checked-out repo under `scripts/`
- kept the existing installer/systemd path for production installs that do not use Docker Compose
- added regression coverage so Docker update mode stays packaged in both root and server updater scripts

## Release Notes

- This is an experimental update. Use `sana-update latest-experimental` to pull it after the updater is installed, or `git pull` then `bash scripts/update_from_github.sh latest-experimental` in a Docker checkout.
# Sana-Chan Version 4.3.31 Experimental

Version 4.3.31 adds launch readiness and Discord OAuth callback diagnostics for local/public hosting.

## Go-Live Readiness

- added an OAuth Diagnostics page that shows the exact Discord callback URL, public URL status, OAuth client ID/secret status, invite client ID status, and FreeDNS-friendly URL guidance
- tightened Production Health, Install Doctor, Release Checklist, and Go Live Checklist with stable public URL, Discord callback URL, and Google Play tester account checks
- added a Bot Owner sidebar link and Command Center entry for OAuth Diagnostics
- added regression coverage for callback URL calculation, quick-tunnel warning behavior, and keeping the Default Google Play tester account low-access

## Release Notes

- This is an experimental update. Use `sana-update latest-experimental` to pull it.
# Sana-Chan Version 4.3.30 Experimental

Version 4.3.30 adds a Windows local-server launcher for Hyper-V and Cloudflare quick tunnels.

## Local Server Automation

- added `scripts/windows/start_sana_local_server.ps1` to start the Hyper-V Ubuntu VM, bring up Docker Compose services, open a Cloudflare quick tunnel, capture the generated public URL, update the VM `.env`, and restart the dashboard/bot with the new public URL
- added `scripts/windows/README.md` with manual run and Windows logon scheduled-task instructions
- included the Windows local launcher files in installer payloads and release staging

## Release Notes

- This is an experimental update. Use `sana-update latest-experimental` to pull it.
# Sana-Chan Version 4.3.29 Experimental

Version 4.3.29 is an experimental Docker Compose compatibility fix.

Update scope: Make Docker startup work cleanly on Ubuntu hosts

Changes:
- removes newer optional env_file syntax from docker-compose.yml so older Compose parsers do not reject the file
- moves Docker environment values into the shared service environment block while still allowing .env-based configuration
- documents that Docker Compose v2 (`docker compose`) should be used instead of legacy docker-compose v1 on modern Docker engines
- adds regression coverage to keep incompatible Compose env_file syntax from returning

Notes:
- This is an experimental update. The Ubuntu Hyper-V test VM now runs both dashboard and bot containers successfully with Docker Compose v2.
# Sana-Chan Version 4.3.28 Experimental

Version 4.3.28 is an experimental Docker portability update.

Update scope: Make Sana-Chan easier to move between hosts

Changes:
- upgrades the Dockerfile with archive tooling, non-root runtime, persistent /data paths, and a dashboard healthcheck
- updates Docker Compose to run dashboard and bot as separate services sharing one persistent Sana-Chan data volume
- adds optional PostgreSQL service profile for future testing or migration work
- adds .dockerignore, .env.example, and DOCKER.md for safer setup on VPS, home server, or container hosts
- makes .env optional for compose validation while still loading it automatically when present
- updates release packaging scripts so Docker support files are included in experimental and official releases
- adds packaging coverage to prevent Docker files from being dropped from future release tooling

Notes:
- This is an experimental update. The Docker path is ready for local validation and host testing while you compare free hosting options.
# Sana-Chan Version 4.3.27 Experimental

Version 4.3.27 is an experimental release-hardening polish pass.

Update scope: Guided doctor, clearer imports, and safer game-library feedback

Changes:
- adds a /sana Setup > Doctor action that runs setup, permission, command-sync, release, and runtime checks from Discord
- saves /sana Doctor results into setup test history and links admins to Go Live Checklist, Install Doctor, and Release Checklist
- improves Start Library Game errors when an item is draft, missing media, on another server, or hidden by the current server filter
- adds Game Library import preview guidance so admins know where CSV/archive extraction progress, missing media, and queued worker state appear
- adds regression coverage for the Doctor menu, Doctor summary, Game Library messages, and import preview copy

Notes:
- This is an experimental update. The larger dashboard release, go-live, and install-doctor pages were already present; this pass connects them more directly to Discord and Game Library workflows.
# Sana-Chan Version 4.3.26 Experimental

Version 4.3.26 is an experimental guessing hint formatting fix.

Update scope: Clean imported/admin hint separators in Discord hint posts

Changes:
- replaces pipe separators in displayed guessing hints with spaces
- applies the same cleanup to stored revealed hint text, /hint output, /sana Show Hint, and admin active-game details
- adds startup coverage for imported/admin hints that use pipe-separated fields

Notes:
- This is an experimental update. Final generated hints should no longer show raw CSV-style separators in Discord.
# Sana-Chan Version 4.3.25 Experimental

Version 4.3.25 is an experimental scheduled game message polish.

Update scope: Hide scheduler bookkeeping in public game posts

Changes:
- removes the public "Scheduled game is now live" line from scheduled library games
- removes the public hint-timing-shortened notice while keeping the scaled hint timing behavior
- keeps the useful automatic hint interval and guessing instructions visible to players
- adds startup coverage so the internal scheduler status text does not return to game-start messages

Notes:
- This is an experimental update. Scheduled games should now read like normal player-facing guessing games.
# Sana-Chan Version 4.3.24 Experimental

Version 4.3.24 is an experimental /sana menu action sweep.

Update scope: Make Games menu buttons perform real actions

Changes:
- wires /sana Active Game to show the current channel's active game details instead of pointing at /activegame
- wires /sana Schedule Game to a guided channel picker and scheduling modal
- wires /sana Create Game to an Open Game Library dashboard link
- makes View Categories, Show Hint, and user Active Game show live information from /sana
- updates menu text so fixed buttons no longer point users at hidden commands
- adds startup coverage for guided schedule classes and hidden-command regressions in the Games menu

Notes:
- This is an experimental update. Admin Games menu actions should now either run directly, open a guided flow, or open the dashboard page they need.
# Sana-Chan Version 4.3.23 Experimental

Version 4.3.23 is an experimental /sana Cancel Game fix.

Update scope: Guided current-game cancellation from /sana

Changes:
- changes /sana Cancel Game from hidden command instructions into a real confirmation flow
- cancels the active guessing game in the channel where the /sana flow was opened
- reuses the same active-game cancellation helper for /sana and the legacy direct command
- keeps Cancel Scheduled separate for future queued/starting scheduled games
- adds startup coverage so Cancel Game no longer references /cancelgame

Notes:
- This is an experimental update. Admins can now use /sana to cancel the current game even when simplified commands hide /cancelgame.
# Sana-Chan Version 4.3.22 Experimental

Version 4.3.22 is an experimental scheduled-game auto-hint timing update.

Update scope: Proportional auto-hints between scheduled questions

Changes:
- scales auto-hint timing for scheduled library games when the next scheduled question is sooner than the configured hint interval
- divides the available time into one no-hint phase plus one phase for each generated hint
- keeps direct/manual games on their configured auto-hint interval
- passes the next queued scheduled start time through the scheduled-game worker
- adds regression coverage for the 30-minute, 2-hint schedule example

Notes:
- This is an experimental update. Example: with 2 hints and 30 minutes until the next question, Sana-Chan uses 10-minute hint spacing.
# Sana-Chan Version 4.3.21 Experimental

Version 4.3.21 is an experimental scheduled-game cancellation update.

Update scope: Guided cancellation for future scheduled guessing games

Changes:
- adds Cancel Scheduled to the /sana admin Games menu
- adds a confirmation screen before cancelling queued or starting scheduled games
- cancels all future queued/starting scheduled games for the current server while leaving live games alone
- records an admin audit entry when all scheduled games are cancelled from Discord
- adds startup coverage for the new menu item, confirmation view, and cancellation helpers

Notes:
- This is an experimental update. Use Cancel Game for the current live channel game and Cancel Scheduled for the future schedule queue.
# Sana-Chan Version 4.3.20 Experimental

Version 4.3.20 is an experimental guided guessing-game scheduling and scoring update.

Update scope: Cadence-based bulk scheduling and first-correct scoring

Changes:
- changes /sana Bulk Schedule from exact start-time entry to a guided cadence flow
- lets admins pick minutes, hours, or days, then enter the interval amount and number of questions to queue
- queues each scheduled question on that cadence and notes that new questions replace older active games in the same channel
- changes guessing-game scoring so the first correct answer before the hint limit earns 2 points
- keeps later correct answers worth 1 point until all generated hints are revealed
- adds regression coverage for the new cadence menu controls and point calculation helper

Notes:
- This is an experimental update. Bulk scheduled games still use the existing scheduled-game worker and same-channel replacement behavior.
# Sana-Chan Version 4.3.19 Experimental

Version 4.3.19 is an experimental /sana guessing-game menu update.

Update scope: Guided timeout and bulk scheduling controls in /sana

Changes:
- adds Guess Timeout to the /sana admin Games menu
- adds Bulk Schedule to queue multiple saved library game start times from a guided Discord flow
- adds shared timeout and scheduling helpers so direct commands and /sana flows use the same validation
- keeps bulk scheduling scoped to admins and existing Game Library item validation
- updates startup coverage for the new menu actions and modal/view classes

Notes:
- This is an experimental update. Bulk Schedule accepts up to 20 start times in one modal and skips invalid rows while queuing valid ones.
# Sana-Chan Version 4.3.18 Experimental

Version 4.3.18 is an experimental Game Library activation clarity update.

Update scope: Bulk Enable now activates saved Game Library items for direct play

Changes:
- changes bulk Enable on saved Game Library items to set media-backed items to active and enabled
- changes bulk Disable to set selected saved items to disabled and not picker-enabled
- blocks bulk activation for selected saved items that do not have media attached yet
- improves the Discord Start Library Game error when an item exists but is draft, disabled, or missing media
- updates regression coverage so bulk actions verify both enabled flags and item status

Notes:
- This is an experimental update. Item #29 was not starting because it was still `draft`; direct library starts require `active` items.
# Sana-Chan Version 4.3.17 Experimental

Version 4.3.17 is an experimental Game Library bulk saved-item management update.

Update scope: Bulk enable, disable, and delete for saved Game Library items

Changes:
- adds Saved Items checkboxes on the Game Library dashboard page
- adds bulk Enable Selected, Disable Selected, and Delete Selected actions
- validates selected item IDs server-side with the current admin's existing server access rules
- keeps bulk actions on the stable `/admin/game-library` dashboard route with CSRF protection
- deletes attached Game Library media during bulk delete using the existing media cleanup helper
- adds regression coverage for bulk enable, disable, and delete behavior

Notes:
- This is an experimental update. Bulk delete is permanent for the selected saved items, so filter to the intended server before selecting a large group.
# Sana-Chan Version 4.3.16 Experimental

Version 4.3.16 is an experimental Game Library importer media-format update.

Update scope: Bulk media archive imports for guessing games

Changes:
- confirms Game Library bulk imports accept PNG, GIF, MP3, MP4, and WAV media from archives
- adds regression coverage that imports those requested formats as active library items with the correct media type
- updates the Game Library bulk import help text to say media archive instead of ZIP-only wording
- documents the supported media examples directly on the dashboard importer form

Notes:
- This is an experimental update. The importer already shares Sana-Chan's normal media allowlist; this release locks in the requested PNG, GIF, MP3, MP4, and WAV behavior with tests and clearer dashboard guidance.
# Sana-Chan Version 4.3.15 Experimental

Version 4.3.15 is an experimental `/sana` Start Library Game channel selection fix.

Update scope: Discord guided Game Library start flow

Changes:
- fixes `/sana` > Games > Start Library Game rejecting selected text channels after the channel picker
- resolves Discord's selected channel object back to the real server text channel before opening the setup modal
- replaces the confusing second prompt with a clear access error only when Sana-Chan cannot resolve the selected channel
- adds regression coverage for the channel resolver used by the guided game flow

Notes:
- This is an experimental update. After updating and restarting the bot, picking a channel should open the item/category/random modal instead of sending a second "choose a text channel" message.
# Sana-Chan Version 4.3.14 Experimental

Version 4.3.14 is an experimental `/sana` guided library game update.

Update scope: Start Library Game from the mobile-friendly `/sana` menu

Changes:
- changes `/sana` > Games > Start Library Game from command instructions into an interactive flow
- adds a channel picker followed by a modal for optional library item ID, category filter, and random item mode
- starts the selected Game Library item directly through the existing game starter so permissions, cooldowns, media checks, and audit logs stay consistent
- updates regression coverage so the `/sana` Games menu no longer points users at the hidden `/startlibrarygame` command

Notes:
- This is an experimental update. The legacy `/startlibrarygame` command remains hidden while simplified commands are enabled, but the `/sana` guided flow can now start library games directly.
# Sana-Chan Version 4.3.13 Experimental

Version 4.3.13 is an experimental import control and /sana games menu update.

Update scope: Game Library import cancellation and guided guessing-game access

Changes:
- adds a Cancel button to active Game Library CSV/media archive import jobs in Recent Imports
- lets queued imports cancel immediately and running imports stop cooperatively between archive, index, and row-save steps
- records canceled imports with a canceled status and audit entry instead of leaving them queued or running
- restores an admin Games section inside `/sana` so guessing-game creation and management stay discoverable while simplified slash commands are enabled
- adds regression coverage for import cancellation and the `/sana` Games menu
- stages bot startup regression coverage in experimental releases

Notes:
- This is an experimental update. Canceling a running import stops at the next safe checkpoint; rows already imported before cancellation remain as draft/library items.
# Sana-Chan Version 4.3.12 Experimental

Version 4.3.12 is an experimental Game Library queue recovery update.

Update scope: Background import worker startup and queued import recovery

Changes:
- fixes background jobs staying stuck in `queued` because status updates were missing the job id parameter
- lets Recent Imports restart queued Game Library archive imports after an update or worker crash
- adds regression coverage for marking queued jobs as running
- adds regression coverage for Recent Imports restarting queued Game Library import jobs

Notes:
- This is an experimental update. After updating, open the Game Library page again to let Recent Imports kick any still-queued import jobs forward.
# Sana-Chan Version 4.3.11 Experimental

Version 4.3.11 is an experimental Game Library import lock-resilience update.

Update scope: SQLite lock handling for CSV/media archive imports

Changes:
- saves Game Library archive import rows in short retried write transactions instead of one long transaction
- retries temporary SQLite `database is locked` errors for import rows, import audit logs, and background job status/progress updates
- updates import progress only after row write transactions close
- adds regression coverage for temporary SQLite lock retries

Notes:
- This is an experimental update. Failed jobs from earlier versions can be retried by re-uploading the CSV and archive after updating.
# Sana-Chan Version 4.3.10 Experimental

Version 4.3.10 is an experimental Game Library import reliability update.

Update scope: CSV/media archive background importer

Changes:
- fixes media archive imports failing with `guild_storage_limit` is not defined
- adds the missing guild media size helper used by storage-limit checks
- applies server-level and global guild storage limits during CSV/media archive imports
- adds regression coverage for importing a CSV row with matching media through the background importer path

Notes:
- This is an experimental update. Failed jobs from earlier versions can be retried by uploading the CSV and archive again after updating.
# Sana-Chan Version 4.3.9 Experimental

Version 4.3.9 is an experimental Game Library import visibility update.

Update scope: Bulk CSV/media archive import feedback

Changes:
- adds a Recent Imports panel to the Game Library page
- shows accepted CSV filename, media archive filename, archive size, extraction stage, indexed media count, rows seen, imported items, attached media, missing media, skipped rows, timestamps, and failures
- updates the media archive queue notice so admins know to watch Recent Imports after submitting a CSV plus archive
- adds regression coverage proving `.csv` and `.7z` import job progress appears on the Game Library page

Notes:
- This is an experimental update. CSV-only imports still finish immediately; archive-backed imports run as background jobs and update when the page is refreshed.
# Sana-Chan Version 4.3.8 Experimental

Version 4.3.8 is an experimental Game Library route stability update.

Update scope: Dashboard Game Library filter and action buttons

Changes:
- makes the Game Library filter, add, import, edit, status, and delete forms submit explicitly to the dashboard Game Library route
- keeps the admin key and selected server context attached to Game Library actions
- adds regression coverage for Game Library filter, status, edit, and delete requests staying on the dashboard route

Notes:
- This is an experimental update. If a Game Library button still shows ERR_CONNECTION_REFUSED after updating, restart the dashboard service and check the dashboard journal for the request that triggered it.
# Sana-Chan Version 4.3.7 Experimental

Version 4.3.7 is an experimental release packaging cleanup for the sidebar consistency update.

Update scope: Sidebar regression coverage and release tooling

Changes:
- includes the Moderator sidebar consistency regression test in the released commit
- updates release tooling so sidebar layout tests are staged with future releases

Notes:
- This is an experimental update. The user-facing sidebar fix was introduced in 4.3.6; this keeps the test and release tooling in sync.
# Sana-Chan Version 4.3.6 Experimental

Version 4.3.6 is an experimental sidebar consistency update.

Update scope: Dashboard sidebar role display

Changes:
- makes the admin sidebar use the logged-in user's maximum scoped role for menu visibility
- keeps page access checks per-server so users still only access servers/actions they are allowed to use
- fixes Moderator menu links disappearing on pages where the selected server role is lower
- adds a regression test for the full Moderator menu staying visible across selected-server contexts

Notes:
- This is an experimental update. If the browser still shows old sidebar content, hard-refresh once after updating.
# Sana-Chan Version 4.3.5 Experimental

Version 4.3.5 is an experimental public gallery media display fix.

Update scope: Public dashboard gallery and cached page recovery

Changes:
- prefers local `/media/` URLs for gallery display when originals exist on the server
- keeps external/public media URLs as secondary links instead of letting stale external links break previews
- falls image previews back from thumbnail to original media when a thumbnail fails
- adds a visible broken-image fallback style instead of a collapsed black strip
- bumps the service worker cache version so browsers refresh stale public dashboard markup
- updates the public no-results label from SDAC to Sana-Chan

Notes:
- This is an experimental update. After updating, hard-refresh the browser once if it still shows cached SDAC branding or broken image markup.
# Sana-Chan Version 4.3.4 Experimental

Version 4.3.4 is an experimental dashboard recovery and background import update.

Update scope: Dashboard loading and Game Library archive imports

Changes:
- fixes a dashboard syntax issue that could stop pages, login, and media routes from loading
- queues Game Library CSV imports with media archives as background jobs instead of extracting inside the web request
- adds import job progress snapshots for reading CSV, opening archives, indexing archive media, importing rows, and completion
- cleans up staged CSV/archive files after successful or failed import jobs

Notes:
- This is an experimental update. Use the Jobs page to watch archive import progress after submitting a CSV with media archive.
# Sana-Chan Version 4.3.3 Experimental

Version 4.3.3 is an experimental upload limit fix for dashboard submissions.

Update scope: Dashboard and nginx upload handling

Changes:
- raises the packaged nginx dashboard upload limit default from `100M` to `250M`
- adds a dashboard-side request cap controlled by `SDAC_DASHBOARD_MAX_CONTENT_MB` or `SDAC_DASHBOARD_MAX_CONTENT_BYTES`
- returns a clearer 413 message when an upload is too large
- updates release tooling so nginx installer/template changes are staged with future releases

Notes:
- This is an experimental update. After installing, rerun the nginx site installer or set `client_max_body_size 250M;` in the live nginx site and reload nginx.`r`n`r`n# Sana-Chan Version 4.3.2 Experimental

Version 4.3.2 is an experimental release packaging cleanup for the archive import update.

Update scope: Release tooling and archive import coverage

Changes:
- includes the ZIP/TAR archive import test coverage in the experimental release commit
- updates the experimental release helper so future test and official-helper changes are staged correctly
- removes unsupported GitHub release metadata from the official release verification helper

Notes:
- This is an experimental update. Use `sana-update latest-experimental` to pull it.
# Sana-Chan Version 4.3.1 Experimental

Version 4.3.1 is an experimental media archive import update.

Update scope: Guess Game Library bulk media imports

Changes:
- allows Game Library bulk media archives to use `.zip`, `.7z`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`, and `.rar`
- keeps existing CSV `media_filename` matching behavior for nested paths and basenames
- adds safe archive member filtering so path traversal entries are ignored
- adds optional `py7zr` and `rarfile` dependencies for 7z/RAR support
- updates the dashboard upload picker to advertise the new archive formats
- adds coverage for TAR media archive imports alongside the existing ZIP import test
- updates release tooling so requirements changes are staged with future releases

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
- RAR imports may require an extraction backend on the server, such as `unar`, `unrar`, or `bsdtar`, in addition to the Python `rarfile` package.

# Sana-Chan Version 4.3.0 Official

Version 4.3.0 is an official release-readiness polish update for public launch preparation.

Update scope: Go-live confidence, dashboard polish, command auditing, app-store readiness, release notes safety, self-tests, and owner/admin guidance

Changes:
- adds a Bot Owner Go Live Control Room combining checklist readiness, notifications, release state, app-store readiness, operations counts, blockers, and manual launch steps
- adds a Release Notes Preview page so only the current release notes are reviewed before publishing
- adds Self Tests for Discord OAuth, bot heartbeat, upload path, vote/review flow, invite flow, release channel, and mobile layout checks
- adds a Bot Command Cleanup Audit page for confirming the simplified public command surface and /sana-first workflow
- adds an App Store Readiness page for package name, target SDK, Android version, version code, signed bundle, and Play listing status
- adds a Mobile Dashboard Pass checklist for sidebar, selectors, action buttons, media previews, tables, cards, and app login/update flows
- adds Guided Empty States guidance so empty tables/pages have clear user-facing next actions
- adds a Role Permission Simulator hub that links directly into Preview As for user/server access checks
- adds a First Install Success page for owner setup confirmation, invite status, server scores, next steps, and wiki access
- adds an Admin Activity Digest for recent submissions, reports, moderation, audit events, and queued jobs
- aligns the Android app shell/package/build metadata to version 4.3.0
- adds official release tooling that promotes the validated commit to both latest-experimental and latest-official when requested

Notes:
- This is an official update. `latest-official` and `latest-experimental` should both point to this validated build after release.

# Sana-Chan Version 4.2.50 Experimental

Version 4.2.50 is an experimental full polish pass for release readiness and daily operations.

Update scope: Dashboard hubs, setup workflow, moderator workflow, safe mode, public pages, app updates, and support reporting

Changes:
- adds a Bot Owner Release Center that combines release status, launch checks, safe mode, install/UI tools, and support reporting links
- adds Dashboard Safe Mode so Bot Owners can temporarily force default theme/layout if custom UI settings break pages
- adds a first-run Setup Wizard for server owners with direct fix buttons for invite, command name, channels, categories, moderation defaults, setup test, and finish
- adds a Moderator Workspace focused on needs-review items, reports, quarantine, recent removals, reason presets, audit log, and Game Library access
- adds a Report A Problem page that generates a support-ready page/server/role/release/browser bundle without secrets
- polishes public About and Setup Guide language around Sana-Chan, /sana, and the guided setup path
- adds a dedicated in-app Updates panel with current version, recommended channel, APK links, checksums, release notes, and report-problem links
- exposes Release Center, Setup Wizard, Moderator Workspace, and Report A Problem in dashboard navigation and app bootstrap routes
- fixes the Go Live checklist limits lookup so Release Center and Go Live pages render reliably

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.49 Experimental

Version 4.2.49 is an experimental dashboard and app polish pass.

Update scope: Dashboard polish, app diagnostics, release checks, and navigation

Changes:
- moves Game Library from Server Owner to Moderator access and sidebar navigation
- adds a Bot Owner UI Preview page with shared controls, badges, bubbles, moderation cards, tables, and empty states for visual QA
- expands UI Health with automated layout check guidance and a direct UI Preview link
- adds a Playwright-backed dashboard layout checker for desktop, tablet, and mobile overflow screenshots
- improves the Invite Bot page with OAuth, permission, setup, and public-doc readiness cards
- expands app diagnostics with backend reachability, cookie name, Discord login URL, invite URL, and release-change status
- adds mobile moderation/card CSS so media previews and action buttons wrap more reliably on small screens
- updates release tooling so the new layout checker and app diagnostics source are staged with future experimental releases

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.48 Experimental

Version 4.2.48 is an experimental dashboard metric bubble layout fix.

Update scope: Dashboard shared theme and server health cards

Changes:
- gives Server Health metric bubbles dedicated layout classes so they are not treated like tiny inline status badges
- stacks each bubble label, value, and detail safely so storage forecasts, counts, and long server details do not overlap
- adds shared bubble/grid safety rules for future metric-pill and bubble-card dashboard elements
- keeps normal badges, tags, and submission status pills compact while preventing their icon dot from shrinking

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.# Sana-Chan Version 4.2.47 Experimental

Version 4.2.47 is an experimental embedded Layout workbench correction.

Update scope: Dashboard theme/layout workbench

Changes:
- changes the Theme page workbench iframe to use an embedded Layout view without injecting the full admin sidebar
- moves Page Layout controls into the workbench right-side panel so the selected item editor stays visible
- adds editable Menu and Home button items to the workbench item list
- keeps Menu/Home out of the dashboard card grid while allowing their text, font, style, visibility, and lock state to be edited
- fixes item move controls so only movable dashboard cards can be reordered

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.46 Experimental

Version 4.2.46 is an experimental Layout workbench usability update.

Update scope: Dashboard theme and layout editor

Changes:
- adds a right-side Editable Items panel to the Layout workbench so owners can select dashboard objects directly
- adds non-drag Move Up and Move Down controls for environments where iframe drag-and-drop is awkward
- adds editable text label, main text/number, font size, object size, color style, visibility, and lock/unlock controls
- saves the new font size and locked state safely with layout item properties

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.45 Experimental

Version 4.2.45 is an experimental release helper staging fix.

Update scope: Release validation and release tooling

Changes:
- commits the Sana-Chan web manifest smoke-test expectation into both root and server copies
- updates the experimental release helper so future smoke-test changes are staged automatically
- keeps the Theme page embedded layout workbench from 4.2.43 and the validation alignment from 4.2.44 intact

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.44 Experimental

Version 4.2.44 is an experimental release smoke-test alignment update.

Update scope: Release validation

Changes:
- updates the pre-release smoke test to expect the Sana-Chan web manifest short name
- keeps the 4.2.43 Theme page workbench changes intact
- verifies the release process against the current Sana-Chan branding instead of the legacy SDAC label

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.43 Experimental

Version 4.2.43 is an experimental Theme page workbench update.

Update scope: Dashboard theme and layout management

Changes:
- renames the Theme page preview area to Live Theme Preview for clearer owner workflow
- embeds the full Layout editor inside the Theme page so owners can adjust object position, card sizing, sidebar width, spacing, background placement, and density from the same page
- keeps the existing standalone Layout page available for direct access

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.42 Experimental

Version 4.2.42 is an experimental dashboard dropdown readability fix.

Update scope: Shared dashboard form styling

Changes:
- forces themed dashboard dropdown menus to use a dark option background with white text
- improves selected, hovered, focused, and disabled dropdown option contrast
- keeps existing server selector layout and sidebar behavior unchanged

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# Sana-Chan Version 4.2.41 Experimental

Version 4.2.41 is an experimental Sana-Chan naming, app-auth, and readiness polish update.

Update scope: Sana naming, self-contained app shell, and public URL cleanup

Changes:
- restores dashboard, app, and docs defaults from `thelab.us.to` to `freethefishies.us.to`
- moves the visible Discord control command from `/sdac` to `/sana` and renames visible pause/reset commands to `/sanapause` and `/sanareset`
- removes the Android Capacitor direct-dashboard wrapper fallback so native builds use the packaged Sana-Chan shell
- updates Android app login to prefer browser/Discord authentication and the `sanachan://login-complete` callback
- renames app-facing assets, CSS variables, and preferred app build settings to Sana names while keeping old settings as compatibility fallbacks where needed
- adds a Bot Owner UI Health page for sidebar, server selector, login, release, invite, and layout readiness checks
- adds a native-app bottom navigation bar and updates the app shell to version 4.2.41
- adds `sana-doctor` as the preferred server doctor command while keeping `sdac-doctor` as a compatibility alias

Notes:
- Internal compatibility names such as existing `SDAC_*` environment variables, service names, database names, and installed paths remain supported so existing servers do not break during the rename.
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.40 Experimental

Version 4.2.40 is an experimental Sana-Chan dashboard formatting fix.

Update scope: Dashboard attention card formatting

Changes:
- fixes the What Needs Attention cards so values, labels, and detail text stack cleanly instead of overlapping
- adds shared grid card sizing and wrapping rules for dashboard stat cards
- keeps the existing dashboard theme and page behavior unchanged

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.39 Experimental

Version 4.2.39 is an experimental Sana-Chan dashboard and app polish update.

Update scope: Shared dashboard and Android app UX polish

Changes:
- adds shared dashboard polish for sidebar icon cues, empty states, status badges, table rows, action rows, focus states, and section headings
- improves responsive table and action layouts so admin and moderation pages behave better on mobile
- updates the Android app shell with the darker Sana-Chan glass theme, gradient heading treatment, and polished loading/error panels
- keeps existing page routes, forms, server selector, and sidebar behavior unchanged while improving the shared presentation layer

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.38 Experimental

Version 4.2.38 is an experimental Sana-Chan sidebar layout stabilization update.

Update scope: Dashboard sidebar consistency

Changes:
- forces sidebar role sections to render full-width instead of shrinking to their label contents
- normalizes closed and open sidebar section sizing across dashboard pages
- improves sidebar summary, link, and footer width rules so the menu stays aligned after theme changes
- keeps the existing collapsible sidebar behavior and server selector behavior unchanged

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.37 Experimental

Version 4.2.37 is an experimental Sana-Chan dashboard typography polish update.

Update scope: Dashboard numeric display styling

Changes:
- updates large dashboard counters and metric values to use a heavier rounded display font stack
- adds tabular lining numerals so stat cards, release cards, and metric cards align more like the Sana-Chan banner mockup
- adds subtle glow and shadow treatment to numeric displays while preserving existing page layouts

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.36 Experimental

Version 4.2.36 is an experimental Sana-Chan dashboard theme polish update.

Update scope: Banner-matched visual styling

Changes:
- deepens the dashboard background toward the Sana-Chan banner's near-black navy base
- adds subtle dotted and angled glow texture behind dashboard pages
- strengthens glass-panel cards with blur, brighter cyan/violet edge lighting, and deeper shadows
- updates sidebar sections, active links, invite button, headings, forms, badges, and buttons to better match the banner palette
- updates the PWA theme color to the darker Sana-Chan base color

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.35 Experimental

Version 4.2.35 is an experimental public artifact naming cleanup for Sana-Chan releases.

Update scope: Release asset names

Changes:
- renames public Linux, Ubuntu updater, Windows installer, and Windows updater downloads to `Sana-Chan-*`
- keeps `sana-update` as the main Ubuntu update command and `sanachan-update` as an alias
- updates release workflow artifact names, smoke tests, Windows updater defaults, docs, and helper tooling to use Sana-Chan names
- deletes stale `SDAC-Bot-*` and `sdac-update` assets when updating an existing GitHub release

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.34 Experimental

Version 4.2.34 is an experimental Sana-Chan updater naming cleanup.

Update scope: Ubuntu update command naming

Changes:
- replaces the public `sdac-update` command with `sana-update`
- ships `sanachan-update` as a second readable alias for the same updater
- renames the standalone Ubuntu updater artifact to `Sana-Chan-Ubuntu-Update.sh`
- updates installer output, release workflow checks, doctor detection, helper release tooling, and docs to use the Sana-Chan updater names
- removes the stale `/usr/local/bin/sdac-update` command during updater install so old servers stop showing the old command

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.33 Experimental

Version 4.2.33 is an experimental dashboard visual polish update for the Sana-Chan site.

Update scope: Banner-inspired dashboard styling

Changes:
- restyles the shared dashboard shell with the new Sana-Chan dark navy, cyan, and violet visual direction
- adds richer panel surfaces, subtle glow accents, app-like controls, and clearer form/button focus states
- updates the PWA theme color to match the darker Sana-Chan site style
- keeps the existing sidebar and dashboard behavior unchanged while refreshing the global look

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.32 Experimental

Version 4.2.32 is an experimental domain and store-listing update for the Sana-Chan dashboard and app.

Update scope: Public dashboard URL and Google Play copy

Changes:
- updates source documentation and app defaults for the hosted dashboard URL
- updates hosted dashboard examples, production checks, certbot examples, and app setup docs
- adds reusable Google Play short and full descriptions for Sana-Chan
- keeps `latest-official` unchanged while moving the experimental channel forward

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.31 Experimental

Version 4.2.31 is an experimental guess-library bulk media import update.

Update scope: CSV + ZIP guess imports and Discord anime challenge media

Changes:
- adds optional `media_filename` support to guess-game bulk import CSVs
- lets admins upload a matching media ZIP with the CSV so rows can attach image, video, or audio files during import
- explains the CSV + ZIP workflow directly on the Game Library dashboard page
- updates the example bulk import CSV files to include `media_filename`
- lets `/animechallenge` accept optional Discord media and save it to the selected anime guess mode
- stores normalized answer aliases for Discord-created anime challenges
- adds a test for ZIP media extraction into the Game Library media folder

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.30 Experimental

Version 4.2.30 is an experimental Google Play review account update.

Update scope: Permanent low-access app review login

Changes:
- seeds a permanent low-access `Default` dashboard account for Google Play review
- keeps the review account at the `Not Added` role with no server scope or admin access
- adds a migration test to confirm the review account stays low-access and login-capable

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.

# SDAC Bot Version 4.2.29 Experimental

Version 4.2.29 is an experimental dashboard account helper update for local testing.

Update scope: Dashboard account CLI role support

Changes:
- allows the server-shell dashboard account helper to create or update accounts with the `Not Added` role
- keeps local test-account setup aligned with the dashboard role model added in 4.2.28

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.28 Experimental

Version 4.2.28 is an experimental dashboard access-control update for server-scoped account management.

Update scope: User access, per-server roles, and authentication codes

Changes:
- adds a `Not Added` dashboard role for accounts that have not authenticated or been assigned to a server
- shows each dashboard account's server access on the Users page
- replaces the wide per-server matrix with per-user server dropdowns that only list servers already linked to that user
- adds controls to add a dashboard user to an accessible server
- adds one-time account authentication codes that users can redeem from their account page
- adds database support and tests for account authentication codes

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.27 Experimental

Version 4.2.27 is an experimental Google Play compatibility update for the Sana-Chan Android bundle.

Update scope: Android target API and Play Console notes

Changes:
- raises the Android target API level from 34 to 35 while continuing to compile with SDK 36
- bumps the Sana-Chan app shell/versionCode to 4.2.27 / 42027
- documents that no deobfuscation file is required while Android release minification remains disabled

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.26 Experimental

Version 4.2.26 is an experimental Android signing update for the Sana-Chan Play Store bundle.

Update scope: Signed Android release bundle

Changes:
- adds ignored Android `keystore.properties` support for release signing
- configures the Sana-Chan release build to sign bundles when the private keystore file is present
- bumps the Sana-Chan app shell/versionCode to 4.2.26 / 42026
- updates the Play Store checklist with the signed AAB status and checksum

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.25 Experimental

Version 4.2.25 is an experimental documentation update for preparing Sana-Chan for Google Play upload.

Update scope: Play Store upload checklist

Changes:
- adds `PLAY_STORE_UPLOAD_CHECKLIST.md` with the generated release bundle path, checksum, app identity, signing requirements, Play Console listing items, policy forms, and testing requirements
- documents that the current generated `app-release.aab` is unsigned and must be rebuilt after upload-keystore signing is configured

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.24 Experimental

Version 4.2.24 is an experimental release packaging fix for the Sana-Chan rename.

Update scope: App source release artifact

Changes:
- fixes the installer build script so it creates `Sana-Chan-App-Source.zip`
- keeps the release workflow and dashboard release metadata aligned with the renamed Sana-Chan APK/source assets

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.23 Experimental

Version 4.2.23 is an experimental branding and app package rename for the project transition to Sana-Chan.

Update scope: Bot, Dashboard, and App rename

Changes:
- renames the visible bot, dashboard, PWA, and Android app branding from SDAC to Sana-Chan
- changes the Android package/application ID to `com.baytae.sanachan`
- updates the Android app display name, deep-link scheme, package namespace, and app shell version to 4.2.23
- renames the release workflow app artifacts to `Sana-Chan-Android-Debug.apk` and `Sana-Chan-App-Source.zip`
- keeps legacy `SDAC_*` environment variables, `/sdac`, and updater/service command names for compatibility with existing installs

Notes:
- This is an experimental update. `latest-experimental` should point here after release, while `latest-official` stays unchanged unless promoted later.
# SDAC Bot Version 4.2.22 Experimental

Release date: 2026-07-14

Update scope: Collapsible dashboard sidebar sections

Version 4.2.22 is an experimental dashboard polish update that makes the sidebar role sections collapsible.

Included in this update:
- changes User, Moderator, Server Owner, and Bot Owner sidebar groups into collapsible sections
- keeps the active role section open by default so the current page remains visible
- preserves the unified sidebar scroll area, Menu/Home controls, server selector, Invite Bot action, and account links
- adds regression coverage for collapsible role navigation sections
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.22` is this experimental collapsible sidebar build.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.21 Experimental

Release date: 2026-07-14

Update scope: Go-live readiness checklist

Version 4.2.21 is an experimental go-live hardening update for final bot, dashboard, server, and app readiness checks before public launch.

Included in this update:
- adds a Bot Owner Go Live Checklist page that combines release channel, OAuth, invite, backups, restore tooling, cooldowns, production health, install doctor, slash-command sync, and Android updater checks
- adds a JSON go-live checklist API for automation or future dashboard widgets
- links Go Live Checklist from the Bot Owner sidebar
- adds the page to dashboard sweep coverage so it cannot silently break before launch
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.21` is this experimental go-live readiness build.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.20 Experimental

Release date: 2026-07-14

Update scope: Guided Android app updater

Version 4.2.20 is an experimental app update that adds a guided APK updater for installs outside the Play Store.

Included in this update:
- exposes Android APK release asset URLs and SHA256 digests through the app bootstrap API
- adds an in-app update panel with official and experimental channel cards
- opens APK, checksum, and release links from the app using the native external browser handoff
- shows install steps for Android sideload updates that require user confirmation
- bumps the Android app shell to 4.2.20 with matching Android version metadata
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.20` is this experimental guided app updater build.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.19 Experimental

Release date: 2026-07-13

Update scope: Dashboard sidebar role-section polish

Version 4.2.19 is an experimental dashboard polish update for the admin/sidebar layout.

Included in this update:
- groups dashboard navigation by User, Moderator, Server Owner, and Bot Owner sections
- moves Home next to Menu in the fixed sidebar controls
- combines user identity, server selection, navigation, invite, and account actions into one sidebar scroll area
- removes separate nested sidebar/footer scrolling so the sidebar behaves consistently across screen sizes
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.19` is this experimental dashboard sidebar polish update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.18 Experimental

Release date: 2026-07-13

Update scope: App sidebar Discord login guard

Version 4.2.18 is an experimental app fix for the dashboard sidebar Discord login link inside the Android app.

Included in this update:
- marks the dashboard iframe as an SDAC app view
- preserves that app-view marker through `/app` redirects
- replaces the sidebar Discord OAuth link in app view with guidance to use the native app login button
- keeps the main app Login with Discord button on the working native handoff flow
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.18` is this experimental app sidebar login fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.17 Experimental

Release date: 2026-07-13

Update scope: Android app Discord login handoff

Version 4.2.17 is an experimental app login fix for Android browser cookie isolation and Forbidden pages after Discord OAuth.

Included in this update:
- adds an app-specific Discord login completion page that returns to the Android app through `sdaccompanion://login-complete`
- adds a signed short-lived app login ticket claim endpoint for the companion app
- updates the Android app to claim the ticket and refresh its own dashboard session
- registers the Android deep-link intent for the app login callback
- keeps `latest-official` unchanged until an official promotion is requested

Release channel:
- `version-4.2.17` is this experimental Android login handoff fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.16 Experimental

Release date: 2026-07-13

Update scope: External Discord login launch

Version 4.2.16 is an experimental app login fix for Discord blocking OAuth inside app-owned browser surfaces.

Included in this update:
- opens Discord OAuth with Android's normal external browser through Capacitor App Launcher
- keeps Capacitor Browser as a fallback if external launch fails
- keeps in-app/browser handling for non-Discord dashboard links
- updates app dependencies and Android sync for the launcher plugin
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.16` is this experimental external Discord login launch fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.

# SDAC Bot Version 4.2.15 Experimental

Release date: 2026-07-13

Update scope: Discord OAuth mobile login fix

Version 4.2.15 is an experimental dashboard/app login fix for Discord OAuth opening in mobile app browser flows.

Included in this update:
- removes `prompt=none` from normal Discord OAuth login starts so Discord can show the interactive login/authorize page on mobile
- keeps explicit silent OAuth available only when requested with `silent=1`
- adds regression tests for the generated Discord OAuth authorize URL
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.15` is this experimental Discord OAuth mobile login fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.14 Experimental

Release date: 2026-07-13

Update scope: Native app fetch fallback

Version 4.2.14 is an experimental app connectivity fix for Android WebView fetch failures in the packaged SDACCompanion shell.

Included in this update:
- enables Capacitor's native HTTP bridge for the app shell
- retries `/api/app/bootstrap` through native HTTP when WebView `fetch` fails
- keeps the normal browser fetch path first so dashboard cookies still work when available
- improves the app error screen with dashboard URL, platform details, Retry, and Open Dashboard actions
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.14` is this experimental native app fetch fallback.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.13 Experimental

Release date: 2026-07-13

Update scope: App backend connection fix

Version 4.2.13 is an experimental app connectivity fix for the packaged SDACCompanion shell.

Included in this update:
- allows the standard Capacitor app origin `capacitor://localhost` to call `/api/app/bootstrap` by default
- keeps unknown browser origins blocked unless they are explicitly listed in `SDAC_APP_ALLOWED_ORIGINS`
- adds regression tests for app bootstrap CORS headers
- updates app docs to clarify that the installed app origin is trusted by default
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.13` is this experimental app backend connection fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.12 Experimental

Release date: 2026-07-13

Update scope: Native app login and release readiness polish

Version 4.2.12 is an experimental app/dashboard polish update focused on making the installed app easier to recover, easier to diagnose, and safer to prepare for a full release.

Included in this update:
- adds native in-app browser handling for Discord login from the SDACCompanion shell
- adds Reset App Login and App Diagnostics panels for app session recovery and troubleshooting
- adds a real app update notice using latest experimental and latest official release data
- changes native builds to use the packaged app shell by default, with optional direct-dashboard mode via SDAC_APP_DIRECT_URL
- adds a bot-owner/admin Release Checklist page for release readiness checks
- expands the Invite Bot page into a guided setup flow with OAuth details, permissions, and next-step links
- adds dashboard page-sweep coverage for the release checklist and horizontal overflow layout guards
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.12` is this experimental native app login and readiness polish update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.11 Experimental

Release date: 2026-07-13

Update scope: App sidebar scroll and Discord login state fix

Version 4.2.11 is an experimental app/dashboard stability update focused on stopping horizontal sidebar scrolling and making Discord login more reliable in the installed app flow.

Included in this update:
- clamps the dashboard app shell at the root `html` and `body` levels to prevent left-right page scrolling
- uses dynamic viewport widths for the off-canvas sidebar so it cannot create extra horizontal space in the app WebView
- adds a short-lived server-side Discord OAuth state fallback so app logins can survive external-browser/WebView session changes
- keeps the normal browser OAuth session check in place while allowing valid app callbacks to complete safely
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.11` is this experimental app sidebar scroll and Discord login state fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.10 Experimental

Release date: 2026-07-13

Update scope: App submission media layout fix

Version 4.2.10 is an experimental dashboard/app polish update focused on restoring the submission image layout and keeping action buttons compact in the app view.

Included in this update:
- makes submission cards use an explicit layout order: details, message, media, then actions
- keeps images and videos in the media area instead of visually falling below the action controls
- stops mobile/app submission action buttons from being forced to full-width one-per-line stacks
- keeps moderation controls wrapped side by side where space allows while preserving full-width inputs for removal reasons
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.10` is this experimental app submission media layout fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.9 Experimental

Release date: 2026-07-13

Update scope: Dashboard app sidebar overflow fix

Version 4.2.9 is an experimental dashboard polish update focused on keeping the app/sidebar navigation contained on narrow screens and long-link layouts.

Included in this update:
- keeps sidebar links, Home, and Invite Bot inside the sidebar width
- allows long sidebar labels to wrap instead of overflowing horizontally
- prevents footer account links from widening or spilling outside the sidebar
- keeps the sidebar footer scrollable when account/admin actions take more vertical space
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.9` is this experimental dashboard sidebar overflow fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.8 Experimental

Release date: 2026-07-13

Update scope: Android Kotlin dependency alignment

Version 4.2.8 is an experimental APK packaging fix focused on resolving duplicate Kotlin runtime classes during the SDACCompanion Android debug APK build.

Included in this update:
- aligns Android Kotlin stdlib dependency variants to Kotlin 1.8.22 across app and Capacitor modules
- fixes duplicate class failures between `kotlin-stdlib:1.8.22` and older `kotlin-stdlib-jdk7/jdk8:1.6.21` transitive dependencies
- keeps the Java 21 APK runner, Android SDK 36 install step, Android Gradle plugin 8.9.1, Gradle 8.11.1, and compile SDK 36
- keeps the release workflow building `SDACCompanion-Android-Debug.apk` and its SHA256 checksum
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.8` is this experimental Android Kotlin dependency alignment fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.7 Experimental

Release date: 2026-07-13

Update scope: Android Java toolchain fix

Version 4.2.7 is an experimental APK packaging fix focused on matching the GitHub release runner Java toolchain to the Capacitor 8 Android build requirements.

Included in this update:
- updates the APK build workflow from Java 17 to Java 21 so Capacitor Android can compile its Java 21 sources
- keeps the Android SDK 36 install step from the prior workflow fix
- keeps Android Gradle plugin 8.9.1, Gradle 8.11.1, and compile SDK 36
- keeps the release workflow building `SDACCompanion-Android-Debug.apk` and its SHA256 checksum
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.7` is this experimental Android Java toolchain fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.6 Experimental

Release date: 2026-07-13

Update scope: Android SDK install workflow fix

Version 4.2.6 is an experimental APK packaging fix focused on making the GitHub runner install the Android 36 SDK platform reliably before building the SDACCompanion APK.

Included in this update:
- updates the release workflow to call `sdkmanager` from the runner Android SDK path instead of assuming it is globally on PATH
- keeps Android Gradle plugin 8.9.1, Gradle 8.11.1, and compile SDK 36 from the prior APK compatibility update
- keeps the release workflow building `SDACCompanion-Android-Debug.apk` and its SHA256 checksum
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.6` is this experimental Android SDK install workflow fix.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.5 Experimental

Release date: 2026-07-13

Update scope: Android APK dependency compatibility

Version 4.2.5 is an experimental APK packaging fix focused on satisfying the AndroidX Browser requirements used by the SDACCompanion Capacitor app build.

Included in this update:
- updates the SDACCompanion Android Gradle plugin from 8.7.3 to 8.9.1
- updates the Android Gradle wrapper from Gradle 8.9 to Gradle 8.11.1
- updates the app compile SDK from 34 to 36 for `androidx.browser:browser:1.9.0`
- keeps target SDK at 34 so runtime behavior is not changed by this packaging fix
- keeps the release workflow building `SDACCompanion-Android-Debug.apk` and its SHA256 checksum
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.5` is this experimental Android APK dependency compatibility update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.4 Experimental

Release date: 2026-07-13

Update scope: Android APK build compatibility

Version 4.2.4 is an experimental APK packaging fix focused on making the SDACCompanion Android build complete on GitHub release runners.

Included in this update:
- updates the SDACCompanion Android Gradle plugin from 8.2.1 to 8.7.3
- updates the Android Gradle wrapper from Gradle 8.2.1 to Gradle 8.9
- keeps Capacitor Android Java compatibility pinned to Java 17
- keeps the release workflow building `SDACCompanion-Android-Debug.apk` and its SHA256 checksum
- keeps the app source zip and bot installer/update artifacts in the same release
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.4` is this experimental Android APK build compatibility update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.3 Experimental

Release date: 2026-07-13

Update scope: Android APK release artifact

Version 4.2.3 is an experimental app release packaging update focused on producing an installable SDACCompanion Android APK whenever release updates are published.

Included in this update:
- builds the SDACCompanion Capacitor web shell during the GitHub release workflow
- syncs the Android project before packaging
- publishes `SDACCompanion-Android-Debug.apk` as a release download for sideload testing
- publishes `SDACCompanion-Android-Debug.apk.sha256` so the APK can be verified after download
- keeps `SDACCompanion-App-Source.zip` and the normal bot installer/update artifacts in the same release
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.3` is this experimental Android APK release artifact update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.2 Experimental

Release date: 2026-07-13

Update scope: App release artifact and release note cleanup

Version 4.2.2 is an experimental release packaging fix focused on shipping the SDACCompanion app source with updates and keeping each GitHub release note body limited to only that update.

Included in this update:
- adds the SDACCompanion app source as a separate release download
- publishes `SDACCompanion-App-Source.zip` as a GitHub release artifact
- excludes generated app folders, local app env files, and Android signing files from the app source artifact
- fixes the release workflow so each release uses only the newest top release note section
- keeps `latest-official` on Version 4.2.0 until an official promotion is requested

Release channel:
- `version-4.2.2` is this experimental app packaging and release note cleanup update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.1 Experimental

Release date: 2026-07-13

Update scope: Remembered dashboard logins

Version 4.2.1 is an experimental login stability update focused on keeping Discord and admin dashboard sessions remembered across browser visits and dashboard restarts.

Included in this update:
- stores a stable local dashboard secret key when `SDAC_SECRET_KEY` is not configured
- keeps `SDAC_SECRET_KEY` support as the preferred production override
- marks successful admin password, account password, account registration, and Discord OAuth logins as persistent sessions
- sets dashboard session cookies to 30 days by default with HttpOnly and SameSite=Lax protections
- ignores the generated `.sdac_secret_key` file so local session secrets are not committed
- adds regression coverage for fallback secret reuse and persistent admin login cookies

Release channel:
- `version-4.2.1` is this experimental remembered-login update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.2.0 until it is promoted.
# SDAC Bot Version 4.2.0 Official

Release date: 2026-07-12

Update scope: Unified dashboard sidebar and saved layout coverage

Version 4.2.0 is an official dashboard polish release focused on making the sidebar consistent across the full dashboard and public page set.

Included in this update:
- changed the dashboard sidebar from multiple collapsible role sections into one continuous navigation section
- kept the Menu button fixed at the top of every sidebar-enabled page
- added a top Home button above the server selector
- preserved the Invite Bot and account actions in the sidebar footer
- kept saved Layout settings applied through the shared sidebar/theme injection path
- strengthened the page sweep to verify sidebar, Home button, single navigation section, server selector hardening, and saved layout variables across all rendered pages
- updated sidebar layout tests to block regressions to the old collapsible sidebar structure

Release channel:
- `version-4.2.0` is this official sidebar and layout consistency update.
- `latest-official` points to this build after publishing.
- `latest-experimental` already included the prior experimental identity setup work that is now part of this official build.
# SDAC Bot Version 4.1.4 Experimental

Release date: 2026-07-12

Update scope: Optional setup identity steps

Version 4.1.4 is an experimental setup polish update that makes bot name and bot image choices part of setup without making either one required.

Included in this update:
- shows Bot Name and Bot Image as optional recommended setup items in the Discord setup wizard
- keeps required setup readiness focused on channels, categories, and core permissions
- tracks selected bot name and global bot image as completed recommended items once configured
- adds Bot Name and Bot Image to the dashboard Setup Checklist as optional recommended items
- updates setup wording so owners know both identity choices are optional during setup
- adds test coverage that bot name and bot image setup rows remain optional

Release channel:
- `version-4.1.4` is this experimental optional setup identity update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.1.0 until it is promoted.
# SDAC Bot Version 4.1.3 Experimental

Release date: 2026-07-12

Update scope: Dashboard and Discord bot image controls

Version 4.1.3 is an experimental identity update that lets bot owners change the bot's global Discord image from either the dashboard or Discord.

Included in this update:
- added `/sdac` -> Setup -> Bot Image for bot owners
- added a Bot Image button to the setup wizard's final page
- added dashboard Settings controls for global bot image upload or HTTPS image URL
- validates PNG, JPEG, GIF, and WebP bot images up to 8 MB
- stores bot image update metadata in config and audit logs
- keeps per-server bot nicknames separate from the global bot image
- added validation coverage for bot image URL and image payload handling
- updated admin docs for the new bot image flows

Release channel:
- `version-4.1.3` is this experimental bot image control update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.1.0 until it is promoted.
# SDAC Bot Version 4.1.2 Experimental

Release date: 2026-07-12

Update scope: Discord bot nickname setup

Version 4.1.2 is an experimental Discord setup update that lets admins change the bot's server nickname directly from Discord.

Included in this update:
- added `/sdac` -> Setup -> Bot Name for server admins
- added a Bot Name button to the setup wizard's final page
- applies the nickname immediately in Discord and stores it in each server's config
- supports leaving the name blank to reset the bot back to its global username
- validates Discord nickname limits and gives clear permission errors when Manage Nicknames or role order blocks the change
- added startup test coverage for bot nickname validation
- updated admin docs for the new Discord nickname flow

Release channel:
- `version-4.1.2` is this experimental bot nickname setup update.
- `latest-experimental` points to this build after publishing.
- `latest-official` remains Version 4.1.0 until it is promoted.
# SDAC Bot Version 4.1.1 Experimental

Date: 2026-07-12

Update scope: Dashboard moderation button layout fix

Version 4.1.1 is an experimental dashboard polish update that fixes clipped moderation controls on submission cards.

Included:

- changed submission card headers to wrap controls instead of forcing every action into one row
- made vote, remove, review, and quarantine actions keep stable button sizes without clipping
- made the removal reason form resize cleanly at desktop, tablet, and mobile widths
- mirrored the dashboard layout fix into the server package copy

Release channel:

- `version-4.1.1` is this experimental dashboard button layout fix
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.1.0 until this build is promoted

---
# SDAC Bot Version 4.1.0 Official

Date: 2026-07-12

Update scope: Official server-owner command and release polish

Version 4.1.0 is an official SDAC backend and Discord usability release that promotes the command-simplification work into the official update channel.

Included:

- added a manual Sync Commands action in `/sdac` setup panels and the setup wizard so owners can refresh Discord commands without a full restart
- expanded setup status and setup tests with command visibility, server alias, and duplicate guild-command cleanup details
- added a command visibility audit to protect the simplified public command surface
- added dashboard and app metadata links for the GitHub repository and wiki/setup docs
- added a Bot Owner Home restart warning when the dashboard release is newer than the bot heartbeat release
- updated server-owner docs and wiki guidance for invite, setup, custom command aliases, command sync, and release restart checks

Release channel:

- `version-4.1.0` is this official server-owner command and release polish update
- `latest-official` points to this build after publishing
- `latest-experimental` remains available for future experimental builds

---
# SDAC Bot Version 4.0.8 Experimental

Date: 2026-07-12

Update scope: Server command launcher aliases and duplicate slash-command cleanup

Version 4.0.8 is an experimental Discord setup update that lets each server choose an optional command launcher while keeping `/sdac` as the stable fallback.

Included:

- added per-server command launcher support so owners can sync an alias like `/pepo` during setup
- added a Command Name control to the setup wizard and `/sdac` setup submenu
- kept `/sdac` available on every server even when a custom launcher is configured
- fixed duplicate Discord slash commands by clearing guild-specific copied commands and syncing guild commands as alias-only
- added GitHub and Wiki link buttons to the `/sdac` control center for easier user access
- added a Codex handoff file with project rules, release policy, and reviewer notes

Release channel:

- `version-4.0.8` is this experimental custom command launcher update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.7 Experimental

Date: 2026-07-12

Update scope: Mobile-friendly `/sdac` panels and simplified slash commands

Version 4.0.7 is an experimental Discord usability update focused on mobile users and cleaner command discovery.

Included:

- changed `/sdac` from dropdown-first navigation to tap-friendly button panels
- kept section-specific `/sdac` submenus for submissions, guessing games, anime profiles, setup, backups, and moderation
- limited synced slash commands by default to `/sdac`, `/submit`, `/guess`, and `/hint`
- kept legacy direct commands available behind `SDAC_SIMPLIFIED_COMMANDS=0` for troubleshooting or power-user installs
- replaced old `/sdac` help browser actions with concise in-panel help that matches simplified mode
- updated README command docs and startup tests for the simplified command surface

Release channel:

- `version-4.0.7` is this experimental mobile panel and simplified slash-command update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.6 Experimental

Date: 2026-07-12

Update scope: Guided command hub submenu fix

Version 4.0.6 is an experimental usability patch for the `/sdac` guided command hub.

Included:

- changed `/sdac` top-level choices to open section-specific submenus instead of leaving the main menu visible
- added dedicated submenus for submissions, guessing games, anime profiles, setup, backups, and moderation
- added a Back button so users and admins can return to the main `/sdac` hub cleanly
- kept advanced User Help and Admin Help as separate command browser views
- preserved the setup wizard launch from the Setup submenu

Release channel:

- `version-4.0.6` is this experimental guided command hub submenu fix
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.5 Experimental

Date: 2026-07-12

Update scope: Guided Discord command hub

Version 4.0.5 is an experimental Discord command simplification update.

Included:

- added `/sdac` as a guided control center for users and admins
- grouped common user actions into dropdown paths for submissions, guessing games, anime profiles, and help
- grouped common admin actions into dropdown paths for setup, setup status, setup tests, diagnostics, backups, moderation, and advanced help
- routed setup from `/sdac` into the existing button/select setup wizard
- updated command help and README docs so `/sdac` is the first command users see
- added startup test coverage for the new guided hub command

Release channel:

- `version-4.0.5` is this experimental guided command hub update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.4 Experimental

Date: 2026-07-12

Update scope: Usable Anime Activities commands and MyAnimeList profile import

Version 4.0.4 is an experimental Anime Activities usability update.

Included:

- enabled the Anime Activities slash command set by default while keeping `SDAC_ENABLE_ANIME_COMMANDS=0` as the disable switch
- added `/animeprofileimport username` to import public MyAnimeList profile data into a user anime profile
- updated the Anime Activities dashboard command list so it shows usable slash-command syntax and MyAnimeList import support
- updated command documentation and smoke coverage for the new anime profile import flow
- added focused bot tests for default Anime command registration and MyAnimeList summary formatting

Release channel:

- `version-4.0.4` is this experimental Anime Activities command usability update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.3 Experimental

Date: 2026-07-11

Update scope: Guess-game CSV example and Anime Activities library seeding

Version 4.0.3 is an experimental admin workflow update for guess-game bulk imports and Anime Activities.

Included:

- added a checked-in example CSV for Game Library bulk imports
- added a Game Library "Download an example CSV" link at `/admin/game-library/example.csv`
- added Anime Activities seeding so admins can create one draft Game Library item for every anime activity key
- added duplicate protection when seeding existing Anime Activity modes for a server
- added smoke and focused test coverage for the example CSV and Anime Activities seed workflow

Release channel:

- `version-4.0.3` is this experimental Anime Activities and CSV example update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.2 Experimental

Date: 2026-07-11

Update scope: Companion app dependency security cleanup

Version 4.0.2 is an experimental security maintenance build for the official companion app scaffold.

Included:

- upgraded the companion app to Capacitor 8 and Vite 8 patched tooling
- removed the vulnerable dev-only `@capacitor/assets` helper and its stale asset generation script
- regenerated the companion app npm lockfile with patched transitive packages
- verified the companion app with a clean `npm audit` and production build
- updated companion app build docs so they no longer reference the removed asset generation command

Release channel:

- `version-4.0.2` is this experimental dependency security cleanup
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.1 Experimental

Date: 2026-07-11

Update scope: Fluid dashboard shell and dedicated removal reasons page

Version 4.0.1 is an experimental responsive layout and moderation navigation patch.

Included:

- converted the shared dashboard shell sizing from fixed layout pixels to fluid clamp/rem/percentage-based CSS variables
- made sidebar width, content width, collapsed gutter, layout gaps, panel padding, and grid minimums scale across viewport sizes
- added shared overflow guards for dashboard tables, forms, inputs, selects, textareas, and buttons
- added a dedicated `/admin/removal-reasons` page for preset removal reasons
- updated the sidebar and Staff Home "Removal Reasons" links so they no longer hard-link to Review Queue
- added the removal reasons route to the all-page dashboard sweep

Release channel:

- `version-4.0.1` is this experimental responsive layout and moderation navigation patch
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 4.0.0 until this build is promoted

---
# SDAC Bot Version 4.0.0 Full Release

Date: 2026-07-11

Update scope: Full backend, dashboard, bot, installer, and release-readiness promotion

Version 4.0.0 is a full SDAC release that promotes the current 3.1.x experimental backend polish into a stable full-release line.

Included:

- consolidated the backend simplification work for moderators, server owners, and bot owners
- retained scoped multi-server dashboard access so users only see servers they belong to while supporting different roles per server
- includes the polished shared sidebar, centered dashboard layout, visible Invite Bot action, and hardened server selector
- includes logged-in dashboard voting for posted submissions with vote/unvote support
- includes the updated guessing-game scoring rule where points are only blocked after all generated hints are revealed
- includes release banner/version synchronization fixes for latest experimental and official channels
- keeps experimental anime slash commands opt-in with `SDAC_ENABLE_ANIME_COMMANDS` so the default bot command list stays focused
- includes release-readiness tooling, page sweep coverage, bot startup coverage, public invite coverage, and server mirror validation

Validation completed before publishing:

- full local unit test discovery passed
- core Python compile check passed
- backend release-readiness gate passed
- pre-release smoke test passed
- PostgreSQL export helper help check passed
- Git whitespace check passed

Release channel:

- `version-4.0.0` is this full release
- `latest-official` points to this build after publishing
- `latest-experimental` remains available for future experimental builds

---
# SDAC Bot Version 3.1.25 Experimental

Date: 2026-07-11

Update scope: Dashboard voting and hint scoring adjustment

Version 3.1.25 is an experimental user interaction and guessing-game scoring patch.

Included:

- added logged-in dashboard voting for posted submissions
- made dashboard voting toggleable so users can remove their own vote
- scoped dashboard votes to servers the logged-in account can access
- disabled public gallery caching for logged-in users so vote buttons and vote state render correctly
- changed guessing-game scoring so hints only block points after all generated hints have been revealed
- updated hint messaging to explain that points remain available until generated hints are exhausted
- added regression coverage for dashboard vote/unvote and the revised hint scoring rule

Release channel:

- `version-3.1.25` is this experimental dashboard voting and hint scoring patch
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.24 Experimental

Date: 2026-07-10

Update scope: Invite action, centered dashboard content, and command cleanup

Version 3.1.24 is an experimental dashboard polish and bot command cleanup update.

Included:

- added a visible Invite Bot action to the shared sidebar footer so bot installation is easy to find
- restored centered dashboard content within the available page area beside the sidebar
- kept the sidebar server selector containment from 3.1.23 intact
- moved experimental anime slash commands behind `SDAC_ENABLE_ANIME_COMMANDS` so they do not register by default
- removed the experimental anime section from the default `/commands` help menu
- added regression coverage for the Invite Bot action, centered layout CSS, and default command registry cleanup

Release channel:

- `version-3.1.24` is this experimental dashboard polish and command cleanup patch
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.23 Experimental

Date: 2026-07-10

Update scope: Sidebar server selector containment

Version 3.1.23 is an experimental dashboard layout patch.

Included:

- hardened the shared sidebar server selector so it stays inside the sidebar on every admin page
- isolated the sidebar switcher as a one-column grid so page-level form styles cannot stretch it
- added width, inline-size, and overflow guards for long server names inside the selector
- added regression checks to the admin page sweep for the hardened selector CSS

Release channel:

- `version-3.1.23` is this experimental server selector layout patch
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.22 Experimental

Date: 2026-07-10

Update scope: Staff Home collapsed-sidebar layout repair

Version 3.1.22 is an experimental dashboard layout patch.

Included:

- fixed Staff Home collapsed-sidebar layout so page content no longer starts underneath the fixed Menu button
- added a compact desktop collapsed-sidebar gutter for safe page alignment
- kept mobile collapsed-sidebar behavior full-width with no left padding
- added regression coverage for the collapsed-sidebar gutter CSS on rendered admin pages

Release channel:

- `version-3.1.22` is this experimental Staff Home layout patch
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.21 Experimental

Date: 2026-07-10

Update scope: Public bot invite and launch-readiness pages

Version 3.1.21 is an experimental public-availability preparation update.

Included:

- added a public `/invite` page with Discord install link, required scopes, recommended permissions, and after-install setup steps
- expanded bot invite URL generation with configurable client ID, permissions, scopes, public URL, support URL, privacy URL, terms URL, GitHub URL, bot name, and tagline
- added public `/privacy` and `/terms` placeholder pages that can redirect to final hosted policies with `SDAC_PRIVACY_URL` and `SDAC_TERMS_URL`
- added invite, setup guide, privacy, terms, support, and GitHub metadata to the app bootstrap API
- linked the invite page from public navigation and sidebar
- added public-release environment placeholders to installer templates
- added tests for invite URL generation, public invite rendering, public page sweep, and app bootstrap metadata
- included the public invite test suite in the backend release-readiness gate

Release channel:

- `version-3.1.21` is this experimental public bot launch-readiness update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.20 Experimental

Date: 2026-07-10

Update scope: Backend release-readiness polish

Version 3.1.20 is an experimental preparation update for an upcoming full release.

Included:

- added `scripts/release_readiness.py`, a backend release gate for core Python compile checks, server mirror drift, dashboard helper packaging, release metadata, support tools, and focused backend/dashboard tests
- wired backend readiness into the GitHub release workflow before release smoke tests
- wired backend readiness into the manual experimental release helper
- added backend readiness to the release checklist so full-release preparation has one repeatable command path
- included backend readiness output in support bundles alongside `sdac-doctor`
- packaged the readiness checker with the Linux installer and server mirror
- added regression tests to make sure the readiness checker runs and ships with release tooling

Release channel:

- `version-3.1.20` is this experimental backend release-readiness polish update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.19 Experimental

Date: 2026-07-10

Update scope: Sidebar, menu button, and server selector repair

Version 3.1.19 is an experimental dashboard layout fix update.

Included:

- fixed body class injection so sidebar layout classes are merged instead of creating duplicate `class` attributes
- moved the Menu button into the sidebar gutter so it no longer sits over page titles
- added top sidebar spacing so the Menu button does not cover the SDAC Admin brand area
- stopped the sidebar from reusing stale collapsed browser state on page load
- fixed the sidebar server selector so it submits back to the current page instead of always opening the public gallery
- preserved existing query values such as notices while changing server scope
- added regression tests for sidebar layout classes, Menu button rendering, and server selector form behavior

Release channel:

- `version-3.1.19` is this experimental sidebar and server selector fix
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.18 Experimental

Date: 2026-07-10

Update scope: Dashboard page fixes and release banner repair

Version 3.1.18 is an experimental dashboard fix update.

Included:

- fixed the Release Banner so it reads the version fields that `release_status()` actually provides
- resolved floating GitHub release names like `Latest Experimental (3.1.18)` into display versions instead of showing `latest-experimental`
- added local release-note fallback for installed version detection when the environment does not set `SDAC_RELEASE`
- updated `sdac-update` to write the resolved `SDAC_RELEASE` value for future dashboard status checks
- fixed broken sidebar links for Audit and Media pages
- stopped stale browser sidebar-collapse state from hiding the desktop sidebar across pages
- added regression tests for release banner status and sidebar route targets

Release channel:

- `version-3.1.18` is this experimental dashboard page and banner fix
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.17 Experimental

Date: 2026-07-10

Update scope: Dashboard helper extraction and packaging diagnostics

Version 3.1.17 is an experimental cleanup and safety update for the progressive backend rebuild.

Included:

- moved shared dashboard role constants and role normalization into `dashboard_admin_roles.py`
- moved login/register dashboard templates into `dashboard_account_templates.py`
- added packaging coverage so dashboard helper imports must be included in release, install, and update assets
- expanded `sdac-doctor` with dashboard helper file, import, service, and local `/health` diagnostics
- updated release, install, update, and manual experimental-release packaging for the new helper modules
- kept existing dashboard route behavior unchanged while reducing `dashboard.py`

Release channel:

- `version-3.1.17` is this experimental dashboard helper and diagnostics update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.16 Experimental

Date: 2026-07-10

Update scope: Dashboard sidebar extraction

Version 3.1.16 is an experimental refactor slice for the progressive backend cleanup.

Included:

- moved reusable dashboard sidebar definitions and rendering into `dashboard_sidebar.py`
- kept compatibility wrappers in `dashboard.py` so existing routes and templates keep the same function names
- mirrored the sidebar helper module into the server deployment copy
- updated release, install, and update packaging so dashboard helper modules deploy with `dashboard.py`
- kept the admin/public sidebar behavior unchanged while reducing the main dashboard file size
- fixed the likely cause of post-update local dashboard health failures after dashboard helper extraction
- verified the dashboard page sweep, access tests, and pre-release smoke checks locally with `.venv-win`

Release channel:

- `version-3.1.16` is this experimental dashboard sidebar extraction update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.15 Experimental

Date: 2026-07-10

Update scope: Dashboard shell asset extraction

Version 3.1.15 is an experimental refactor slice for the progressive backend cleanup.

Included:

- moved static PWA and sidebar shell assets out of `dashboard.py`
- added `dashboard_shell_assets.py` as the shared source for injected dashboard shell HTML/CSS/JS
- kept route/auth/sidebar behavior unchanged while reducing the main dashboard file size
- mirrored the extracted shell asset module into the server deployment copy
- verified the dashboard page sweep, access tests, and pre-release smoke checks locally with `.venv-win`

Release channel:

- `version-3.1.15` is this experimental dashboard shell extraction update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.14 Experimental

Date: 2026-07-10

Update scope: Refactor guardrail foundation

Version 3.1.14 is an experimental cleanup-foundation update for the progressive backend rebuild.

Included:

- added a reusable dashboard page sweep test for admin and public routes
- verifies shared sidebar injection on dashboard pages that should use it
- treats `/admin/health` as the JSON health API instead of a sidebar page
- uses temporary database, config, media, backup, and status paths so local verification does not mutate live config
- confirmed the new sweep, dashboard access tests, and pre-release smoke checks pass locally with `.venv-win`

Release channel:

- `version-3.1.14` is this experimental refactor guardrail update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.13 Experimental

Date: 2026-07-09

Update scope: Staff Home link verification

Version 3.1.13 is an experimental dashboard verification fix after enabling the local Windows test environment.

Included:

- fixed the Moderator Home audit action so it opens the real audit page
- fixed the Server Owner Home media action so it opens the media cleanup page
- verified the admin dashboard page sweep locally with the Windows virtual environment
- ignored the local `.venv-win/` folder so the Windows test environment stays out of releases
- mirrored the dashboard link fixes into the server deployment copy

Release channel:

- `version-3.1.13` is this experimental Staff Home link verification update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.12 Experimental

Date: 2026-07-09

Update scope: Sidebar layout stabilization

Version 3.1.12 is an experimental dashboard shell update for the admin sidebar.

Included:

- fixed the shared sidebar layout so admin pages start beside the sidebar instead of drifting across the page
- changed the sidebar into a stable full-height app panel
- limited scrolling to the sidebar navigation and footer areas instead of the entire sidebar jumping around
- kept the mobile sidebar drawer behavior separate from the desktop collapsed sidebar behavior
- removed sidebar heading letter spacing so labels stay readable in the narrow panel
- mirrored the sidebar fix into the server deployment copy

Release channel:

- `version-3.1.12` is this experimental sidebar layout fix update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.11 Experimental

Date: 2026-07-09

Update scope: Admin review and setup fixes

Version 3.1.11 is an experimental admin-side reliability and moderation workflow update.

Included:

- added more premade removal reasons for faster moderator actions
- fixed the Review Queue so it includes both pending and needs-review submissions
- kept quarantined submissions out of public viewing by keeping them in needs-review until a moderator posts them again
- fixed the Server Owner Setup Checklist 500 error
- fixed the Moderator Metrics 500 error
- made the Theme color changer show the selected swatches and current hex values clearly
- mirrored the dashboard fixes into the server deployment copy

Release channel:

- `version-3.1.11` is this experimental admin review and setup fix update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.10 Experimental

Date: 2026-07-09

Update scope: Dashboard polish and documentation

Version 3.1.10 is an experimental dashboard cleanup and video prep update.

Included:

- cleaned up dashboard removal controls so the reason dropdown is labeled and wide enough to read
- renamed the free-text removal field to `Audit note (optional)` so moderators know where the note is saved
- applied the same clearer removal controls to the moderation pending queue
- added `MASTER_VIDEO_SCRIPT.md` as a recording guide for explaining the bot, dashboard, app, admin roles, update policy, and where to find each feature
- mirrored the dashboard cleanup into the server deployment copy

Release channel:

- `version-3.1.10` is this experimental dashboard polish update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.9 Experimental

Date: 2026-07-09

Update scope: Release pipeline update

Version 3.1.9 is an experimental release alias title fix.

Included:

- kept moving alias release titles versioned so updater summaries can resolve `latest-experimental` to the current version
- preserved latest-section-only release notes from the prior release pipeline fix
- ensured future `latest-experimental` releases use titles like `Latest Experimental (3.1.9)` instead of only the alias name

Release channel:

- `version-3.1.9` is this experimental release pipeline update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.8 Experimental

Date: 2026-07-09

Update scope: Release pipeline update

Version 3.1.8 is an experimental release sync fix.

Included:

- fixed release workflow smoke tests so scoped dashboard access is tested with a bot-owner session
- changed GitHub release publishing to use only the newest RELEASE.md section instead of the entire release history
- made existing GitHub release objects update their title and notes when assets are refreshed
- republished latest-experimental through the normal release workflow so updater resolution and installer assets stay in sync

Release channel:

- `version-3.1.8` is this experimental release pipeline update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.7 Experimental

Date: 2026-07-09

Update scope: Bot update

Version 3.1.7 is an experimental per-server dashboard access update.

Included:

- changed dashboard admin role checks to use the user's effective role for the selected server
- limited admin/server-owner server dropdowns to servers where the user has the required role for that page
- allowed one account to have different roles on different servers through the existing per-server access table
- stopped blank dashboard-user server scope from granting access to every server for non-bot-owner users
- kept Bot Owner access global while keeping admins and server owners scoped to their assigned servers

Release channel:

- `version-3.1.7` is this experimental bot update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.6 Experimental

Date: 2026-07-09

Update scope: Bot update

Version 3.1.6 is an experimental admin simplification update.

Included:

- added focused admin pages for setup checklist, category management, permission health, global control, config history, and maintenance mode
- added bot-owner release banner cards to Staff Home so running, official, and experimental versions are visible in one place
- added preset removal reasons to moderation actions and dashboard removals so audit history is easier to scan
- expanded Staff Home and sidebar links so moderators, server owners, and bot owners can reach the simplified workflows directly
- mirrored the dashboard update into the server deployment copy

Release channel:

- `version-3.1.6` is this experimental bot update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.5 Experimental

Date: 2026-07-09

Update scope: Bot update

Version 3.1.5 is an experimental staff backend simplification update.

Included:

- added a role-aware `/admin` Staff Home that sends moderators, server owners, and bot owners to focused workbenches
- added moderator, server owner, and bot owner dashboard modes with role-specific status cards and quick actions
- moved the older admin metrics view to `/admin/overview`
- simplified the admin sidebar into User, Moderator, Server Owner, and Bot Owner sections so routine moderation is separated from server setup and global operations
- kept existing deep admin pages intact for compatibility while making the first backend screen easier to use

Release channel:

- `version-3.1.5` is this experimental bot update
- `latest-experimental` points to this build after publishing
- `latest-official` remains on Version 3.1.0 until this build is promoted

---
# SDAC Bot Version 3.1.4 Experimental

Date: 2026-07-07

Update scope: Bot update

Version 3.1.4 is an experimental server-owner layout preview update.

Included:

- expanded the Server Owner Layout visual test environment so the site layout parameters update the preview live
- added a miniature sidebar, Menu button, content area, filter panel, dashboard cards, and grid sample to the layout sandbox
- made Content Width, Sidebar Width, Card Radius, Panel Padding, Card Grid Minimum, Background Image Opacity, Menu Button Alignment, Background Position, and Density visibly affect the preview before saving
- kept the existing drag/drop dashboard item ordering and selected-item property editing inside the same test environment

Release channel:

- `version-3.1.4` is this experimental bot update
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.1.0 until this build is promoted

---

# SDAC Bot Version 3.1.3 Experimental

Date: 2026-07-07

Update scope: Bot update

Version 3.1.3 is an experimental sidebar menu positioning update.

Included:

- fixed the open sidebar Menu button position so Sidebar Edge places the button just outside the opened sidebar instead of inside the sidebar header area
- kept the collapsed sidebar Menu button on the left edge of the page
- kept the mobile/open button position clamped so it does not overflow narrow screens

Release channel:

- `version-3.1.3` is this experimental bot update
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.1.0 until this build is promoted

---

# SDAC Bot Version 3.1.2 Experimental

Date: 2026-07-07

Update scope: Bot update

Version 3.1.2 is an experimental dashboard sidebar and updater log polish update.

Included:

- fixed the sidebar Menu button so saved Page Left layouts no longer inherit the centered content offset
- changed the default Menu button alignment to Sidebar Edge so the button stays attached to the sidebar when open and returns to the left edge when collapsed
- reduced updater log noise by quieting repeated pip dependency output during server install/update runs
- replaced the full `systemctl status` dump at the end of updates with compact active/inactive service lines
- added an updater failure summary so failed updates end with `Update result: FAILED`, the requested update, the resolved tag, and the resolved version when available
- added installer success/version output so the release installer itself reports `Installer result: SUCCESS` and the packaged version number

Release channel:

- `version-3.1.2` is this experimental bot update
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.1.0 until this build is promoted

---

# SDAC Bot Version 3.1.1 Experimental

Date: 2026-07-07

Update scope: Bot update

Version 3.1.1 is an experimental updater and dashboard sidebar alignment update.

Included:

- added final updater success output that shows `Update result: SUCCESS`
- added `Requested update` to show what the user typed, such as `latest-experimental`
- added `Resolved release tag` and `Resolved version` so moving aliases still report the actual version number
- fixed the dashboard sidebar Menu button alignment so Page Left follows the content area instead of the old sidebar-width offset
- kept Sidebar Edge and Viewport Left as separate editable layout options

Release channel:

- `version-3.1.1` is this experimental bot update
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.1.0 until this build is promoted

---

# SDAC Bot and App Version 3.1.0 Official

Date: 2026-07-06

Update scope: Bot and App update

Version 3.1.0 is an official optimization, operations, and site customization release for the bot and dashboard.

Included:

- added the Admin Optimization dashboard for database, media, cache, watchdog, storage, table, and job visibility
- added Small Server, Medium Server, Large Server, Low Storage, and Low CPU performance presets
- added notification presets for quiet, critical-only, normal, and verbose routing
- added one-click queued optimization actions for thumbnails, media fingerprints, SQLite optimize, cache clearing, and a full optimization suite
- added scheduled bot-side thumbnail pre-generation controlled by dashboard limits
- added scheduled low-impact SQLite maintenance using WAL checkpoint and ANALYZE, while keeping full VACUUM as a queued admin action
- surfaced audit/submissions/guessing exports, storage forecasts, cleanup counts, and recent background jobs from the Optimization page
- fixed dashboard background job queue creation so queued jobs no longer touch undefined OAuth state
- kept per-server storage limits and warnings visible from the new optimization workflow
- added a Server Owner Layout page for content width, sidebar width, card radius, panel spacing, dashboard grid sizing, background image opacity, background position, and compact/comfortable/spacious density
- applied saved layout settings across all themed dashboard and public pages, matching the theme editor behavior
- fixed official release announcements for the moving `latest-official` channel by tracking release fingerprints instead of only the static alias tag
- added a Releases page test button so admins can verify `release_announcements` notification routing immediately

Release channel:

- `version-3.1.0` is this official bot and app build
- `latest-official` points to this build
- `Version 3`, `3`, `v3`, and `version-3` resolve to this official channel
- `latest-experimental` remains available for future test builds

---

# SDAC Bot and App Version 3.0.24 Experimental

Date: 2026-07-02

Version 3.0.24 is an experimental bot and app optimization update that reduces database, media, Discord API, and recurring background load.

Included:

- enabled SQLite busy timeout, foreign keys, WAL mode, and NORMAL synchronous mode for local SQLite installs
- added more database indexes for server/status/date admin, moderation, quarantine, setup-test, submission-report, and submission queries
- moved the rate-limit event server/date index into the migration that owns the table
- added retention cleanup for old setup-test runs, restore-test runs, and closed submission reports
- added global slash-command cooldown buckets for lightweight list/profile/status commands to reduce repeated Discord command load
- enabled image compression by default for new installs while keeping the existing dashboard controls
- added dashboard TTL caching for Owner Portal, Server Health Cards, and media cleanup report data
- added a lazy `/thumbnail/...` route so dashboard galleries can generate/use thumbnails without forcing full original image loads first
- increased dashboard GitHub release and Discord OAuth/member-role cache lifetimes to avoid repeated network lookups during normal browsing
- added longer media and thumbnail cache headers for browser-side reuse

Release channel:

- `version-3.0.24` is this experimental bot and app optimization build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.24 line is validated

---

# SDAC Bot and App Version 3.0.23 Experimental

Date: 2026-07-02

Version 3.0.23 is an experimental bot reset and Bot Owner access-control update.

Included:

- added `/sdacreset confirm:RESET reason:...` so Discord admins can request a bot process restart
- reset requests are audited, write bot status, reply to Discord first, then exit so systemd restarts the bot
- added Bot Owner controls on Owner Portal to remove or restore bot access for a server
- Bot Owner access removal stores contact details and a reason in config
- disabled servers receive the configured reason/contact message when trying to use bot slash commands
- non-Bot-Owners no longer see disabled servers in dashboard server lists
- disabled server features are treated as off by bot and dashboard feature checks

Release channel:

- `version-3.0.23` is this experimental bot and app build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.23 line is validated

---
# SDAC Bot and App Version 3.0.22 Experimental

Date: 2026-07-02

Version 3.0.22 is an experimental anime activities and official-release announcement update.

Included:

- added stable keys for every experimental anime activity while keeping the warning that activities may change or be removed
- added `/animeevent` so admins can post any anime activity prompt to a Discord channel
- added `/animechallenge` so admins can create Game Library guessing items from anime activity modes
- added `/animeprofile` and `/animeprofileview` for experimental member anime favorite/currently-watching profiles
- added `/animeleaderboard` combining monthly submission votes and guessing points
- expanded the Admin Anime Activities page with command entry points and activity keys
- added `release_announcements` notification routing for `/setnotification`
- added a bot scheduler that checks `latest-official` and announces to Discord when the official release changes
- added smoke coverage for the anime activities dashboard entry points

Release channel:

- `version-3.0.22` is this experimental bot and app build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.22 line is validated

---
# SDAC Bot and App Version 3.0.21 Experimental

Date: 2026-07-01

Version 3.0.21 is an experimental bot and app performance update that reduces repeated dashboard, API, media, and Discord lookup work.

Included:

- added short-lived runtime caching for public stats APIs, admin overview metrics, and Discord OAuth guild/user/member-role lookups
- added cache invalidation for stats/API caches when submissions, reports, config, moderation, privacy, or quarantine actions change data
- added gzip compression for larger text, JSON, JavaScript, manifest, and SVG dashboard responses when the browser supports it
- added browser cache headers for media, PWA icon, manifest, service worker, API, and HTML responses
- added nginx template gzip and cache rules for media and PWA assets
- changed My Submissions from a fixed 100-row response to paginated loading
- added database indexes for status/date, user/status/date, created date, guess points, and active game queries
- kept image gallery rendering on generated thumbnails with lazy image loading and full-size originals available when opened

Release channel:

- `version-3.0.21` is this experimental bot and app performance build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.21 line is validated

---
# SDAC Bot and App Version 3.0.20 Experimental

Date: 2026-07-01

Version 3.0.20 is an experimental bot and app update that makes the dashboard installable as a web app.

Included:

- added a Progressive Web App manifest for SDAC
- added a service worker for app install support and light offline shell caching
- added an `/app` entry point that opens the right dashboard/account landing page for the current session
- added an install-app button that appears when the browser supports PWA installation
- added an SVG app icon endpoint and mobile app metadata
- documented the installable SDAC app flow in README
- added PWA endpoints and install metadata to the pre-release smoke test

Release channel:

- `version-3.0.20` is this experimental bot and app build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.20 line is validated

---
# SDAC Bot Version 3.0.19 Experimental

Date: 2026-07-01

Version 3.0.19 is an experimental anime activity catalog update.

Included:

- added 27 anime-related activity ideas across guessing games, community events, profiles, moderation utilities, and advanced challenge modes
- added `/animeactivities` to show the experimental anime activity list in Discord
- added an Admin Anime Activities dashboard page under moderation tools
- each anime activity includes a note that it is experimental and may be changed or deleted in a future release
- added the Anime Activities dashboard page to the pre-release smoke test

Release channel:

- `version-3.0.19` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.19 line is validated

---
# SDAC Bot Version 3.0.18 Experimental

Date: 2026-07-01

Version 3.0.18 is an experimental bot identity management update.

Included:

- added Server Owner controls on Admin Settings to update the bot nickname shown inside a selected Discord server
- added Bot Owner-only control for changing the global Discord bot username
- validates Discord bot names before calling the Discord API and surfaces Discord API failures in the dashboard
- stores each server's bot nickname in config for imports, exports, and future setup flows
- added Admin Settings rendering to the pre-release smoke test

Release channel:

- `version-3.0.18` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.18 line is validated

---

# SDAC Bot Version 3.0.17 Experimental

Date: 2026-07-01

Version 3.0.17 is an experimental doctor-command line-ending hotfix.

Included:

- fixed `sdac-doctor` installing with CRLF line endings that caused `/usr/bin/env: 'bash\r': No such file or directory`
- updated release packaging to normalize extensionless shell wrappers to LF
- added Git line-ending rules for shell/update wrappers
- update/install scripts now strip CRLF from `/usr/local/bin/sdac-doctor` after installation

Release channel:

- `version-3.0.17` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.17 line is validated

---

# SDAC Bot Version 3.0.16 Experimental

Date: 2026-07-01

Version 3.0.16 is an experimental doctor-command packaging hotfix.

Included:

- fixed release payload packaging so `scripts/sdac_doctor.py`, `scripts/sdac-doctor`, and the pre-release smoke script are included
- hardened Ubuntu install/update scripts so `sudo sdac-doctor` is installed even if only `sdac_doctor.py` is present

Release channel:

- `version-3.0.16` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.16 line is validated

---

# SDAC Bot Version 3.0.15 Experimental

Date: 2026-07-01

Version 3.0.15 is an experimental release-safety and diagnostics update.

Included:

- fixed `monthly_leaderboard_scheduler` failing with `21 values for 22 columns`
- added pre-release smoke tests for bot import, dashboard import, key page rendering, migrations, and monthly leaderboard preservation
- wired `tools/release_experimental.ps1` to run the smoke tests before building or tagging
- added `sdac-doctor` server diagnostics for config, database, environment, disk, updater, service status, and recent logs
- added schema migration 16 for dashboard server access and DB-backed Bot Owners
- moved Bot Owner recognition into `dashboard_bot_owners` while keeping `baytae` as bootstrap/rescue owner
- redesigned per-server role management into a user/server role matrix
- added a Bot Owner read-only Preview As page
- added rollback/version commands and service log commands to the dashboard

Release channel:

- `version-3.0.15` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.15 line is validated

---

# SDAC Bot Version 3.0.14 Experimental

Date: 2026-06-30

Version 3.0.14 is an experimental startup hotfix.

Included:

- fixed bot startup after the per-server access update by defining the Bot Owner override username in `bot.py`
- added a bot import/startup regression test that exercises database initialization

Release channel:

- `version-3.0.14` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.14 line is validated

---

# SDAC Bot Version 3.0.13 Experimental

Date: 2026-06-30

Version 3.0.13 is an experimental server-access and diagnostics update.

Included:

- added per-server dashboard roles so a user can be Server Owner on one server and User on another
- added a `dashboard_user_server_access` table with legacy scope backfill
- added an Access Debug page showing role, visibility, selected server, and access source
- added Refresh Discord Servers links that re-run Discord OAuth guild syncing
- added sidebar warnings when an account has no linked servers
- added per-server role management to the Users admin page
- added focused sidebar/server-access regression tests
- added `tools/release_experimental.ps1` to standardize experimental release pushes

Release channel:

- `version-3.0.13` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.13 line is validated

---

# SDAC Bot Version 3.0.12 Experimental

Date: 2026-06-30

Version 3.0.12 is an experimental sidebar server selector fix.

Included:

- fixed the sidebar server selector so it lists every configured server the current user/admin can access
- stopped the selector from depending on public gallery visibility
- made the `baytae` Bot Owner override apply to existing sessions, including older sessions still labeled Server Owner
- kept non-Bot-Owner admin server lists scoped to their stored Discord server access

Release channel:

- `version-3.0.12` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.12 line is validated

---

# SDAC Bot Version 3.0.11 Experimental

Date: 2026-06-29

Version 3.0.11 is an experimental sidebar, filter, and server-scope update.

Included:

- fixed the sidebar Menu button so page-level button styles cannot stretch it across the page
- moved filters into dropdown panels only on Submissions, My Submissions, and Guessing pages
- Discord OAuth now requests the `guilds` scope and stores configured server membership for account scoping
- non-Bot-Owner admin server access now fails closed to the user's stored server scope
- `baytae` is promoted to Bot Owner on login
- added an account server chooser for first/new Discord logins and server switching
- added a Cross Server sidebar section for all-allowed-server views
- added a Server Owner purge tool for non-admin users and submissions in a selected server section
- added a per-server Cross-Server Gallery Visibility feature toggle
- darkened the Theme page file picker styling

Release channel:

- `version-3.0.11` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.11 line is validated

---

# SDAC Bot Version 3.0.10 Experimental

Date: 2026-06-29

Version 3.0.10 is an experimental responsive sidebar repair.

Included:

- fixed sidebar sections stacking incorrectly as horizontal columns
- isolated sidebar navigation from page-level nav styles
- added a collapsible sidebar toggle for desktop pages
- changed mobile behavior to an off-canvas sidebar drawer with a Menu button
- applied the responsive sidebar fix to both the dashboard and server copies

Release channel:

- `version-3.0.10` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.10 line is validated

---

# SDAC Bot Version 3.0.9 Experimental

Date: 2026-06-29

Version 3.0.9 is an experimental sidebar cleanup update.

Included:

- removed the duplicate top navigation bar from sidebar-enabled pages
- kept pagination navigation visible while hiding old header navigation links
- applied the sidebar cleanup to both the dashboard and server copies

Release channel:

- `version-3.0.9` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.9 line is validated

---

# SDAC Bot Version 3.0.8 Experimental

Date: 2026-06-29

Version 3.0.8 is an experimental polls, public sidebar, and release page update.

Included:

- public and not-signed-in pages now render the shared sidebar
- account login always shows the Discord login button
- Discord login now redirects back with a setup notice when OAuth is not configured
- new Discord poll commands: `/createpoll`, `/polls`, `/votepoll`, and `/closepoll`
- new `/admin/polls` dashboard page to create, close, reopen, delete, and review polls
- release page now shows recent version releases and only the latest local patch-notes block
- admin pages keep the full role-aware sidebar

Release channel:

- `version-3.0.8` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.8 line is validated

---

# SDAC Bot Version 3.0.7 Experimental

Date: 2026-06-29

Version 3.0.7 is an experimental public sidebar and Discord-login visibility update.

Included:

- public and not-signed-in pages now render the shared sidebar
- guest sidebar only shows user/public links and account actions
- account login always shows the Discord login button
- Discord login now redirects back with a setup notice when OAuth is not configured
- admin pages keep the full role-aware sidebar

Release channel:

- `version-3.0.7` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.7 line is validated

---

# SDAC Bot Version 3.0.6 Experimental

Date: 2026-06-29

Version 3.0.6 is an experimental dashboard layout polish update.

Included:

- moved the admin overview cards from the gallery landing page to `/admin`
- added a Home link to the admin sidebar
- fixed sidebar rendering on the bare `/admin` route
- extended shared theme styling to public and non-admin pages
- public gallery pages no longer show admin overview metrics

Release channel:

- `version-3.0.6` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.6 line is validated

---

# SDAC Bot Version 3.0.5 Experimental

Date: 2026-06-29

Version 3.0.5 is an experimental dashboard redesign and role-scope update.

Included:

- redesigned admin landing page with persistent sidebar styling and overview panels
- overview panels for known users, submissions by date range, review counts,
  active games, reports, lockouts, last restart, last backup, database size,
  media storage, and bot heartbeat
- all HTML pages now receive shared dashboard theme variables
- Server Owner theme page for color changes and uploaded/linked background images
- normal user accounts can sign in with Discord OAuth
- admin areas now require username/password login; admin Discord OAuth endpoints
  are disabled
- Owner role label changed to Server Owner and is scoped to assigned servers
- new Bot Owner role can access all servers
- Bot Owner sidebar section includes a server selector for switching server views

Release channel:

- `version-3.0.5` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3-3.0.5 line is validated

---

# SDAC Bot Version 3.0.4 Experimental

Date: 2026-06-29

Version 3.0.4 is an experimental dashboard navigation update.

Included:

- admin sidebar is now split into three collapsible sections
- User section contains public/user-facing dashboard links
- Moderation section contains moderator-and-up moderation workflows
- Owner section is visible only to owner accounts
- sidebar links now escape generated labels and URLs before injection

Release channel:

- `version-3.0.4` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until the Version 3.0.3/3.0.4 line is validated

---

# SDAC Bot Version 3.0.3 Experimental

Date: 2026-06-29

Version 3.0.3 is an experimental admin user-control build.

Included:

- new `/admin/users` dashboard tab for account moderation and user controls
- role-aware dashboard promotion rules: admins and owners can promote users up
  to moderator, while only owners can promote users to admin or owner
- dashboard ban rules now enforce role hierarchy so admins and moderators can
  only ban users below their own role
- the `baytae` owner account can ban another owner only after entering a
  server-generated confirmation code
- Discord user lockouts for guessing games, submissions, or both
- `/submit` and `/guess` now block users with active dashboard lockouts
- schema v15 with the `user_restrictions` table

Release channel:

- `version-3.0.3` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on Version 3.0.2 until this build is validated

---

# SDAC Bot Version 3.0.2 Official

Date: 2026-06-29

Version 3.0.2 is an official dashboard account and sidebar completion update.

Included:

- admin sidebar now appears on admin-key dashboard pages outside `/admin/*`,
  including the main submissions gallery, audit page, user profiles, and
  My Submissions
- public gallery navigation now shows account login, registration, account, and
  logout links based on user login state
- dashboard accounts can store a linked Discord user ID
- account registration, admin Settings, and the server CLI can set Discord user
  IDs for accounts
- `/me` and My Submissions now use the linked Discord user ID from the logged-in
  account instead of requiring users to manually search every time
- `/admin/login` now also creates the matching account session for local
  dashboard accounts, so sidebar account links work immediately
- disabled user accounts are logged out when they try to open `/account`

Release channel:

- `version-3.0.2` is this official dashboard completion update
- `latest-official` points to this build
- `Version 3`, `3`, `v3`, and `version-3` resolve to this official channel

---

# SDAC Bot Version 3.0.1 Official

Date: 2026-06-29

Version 3.0.1 is an official submission-flow hotfix.

Included:

- `/submit` no longer takes a category argument
- Step 1 now shows a Discord category selector
- Step 2 asks the user to send one normal message with required image, audio,
  or video media and optional text
- Step 3 shows the preview and confirm/cancel buttons
- removed the hard guided-submission startup block for missing Manage Messages;
  successful submissions can still post even if source-message deletion fails
- updated command docs/help from `/submit category` to `/submit`

Release channel:

- `version-3.0.1` is this official hotfix
- `latest-official` points to this build
- `Version 3`, `3`, `v3`, and `version-3` resolve to this official channel

---

# SDAC Bot Version 3.0 Official

Date: 2026-06-29

Version 3.0 is an official dashboard and account-management release.

Included:

- dashboard accounts can now be registered with email, optional username, and
  password
- dashboard admins can promote users to trusted, moderator, admin, or owner
  roles from the admin Settings page
- server shell account management through `scripts/reset_admin_login.py` for
  create/update, list, disable, enable, delete, and legacy default cleanup
- removed the old default admin password fallback; create a real owner account
  during install or with the CLI helper
- consistent admin sidebar navigation across admin dashboard pages
- Ubuntu and Windows installers now seed an initial dashboard owner account
- submission repost cleanup no longer rolls back a successful submission when
  Discord refuses to delete the source message
- submission reposting now fetches a category channel if Discord has not cached
  it yet
- updater aliases now support `Version 3`, `3`, and `v3`; `Version 2` remains
  pinned to the last official Version 2 release

Release channel:

- `version-3.0` is this official build
- `latest-official` points to this build
- `Version 3`, `3`, `v3`, and `version-3` resolve to this official channel
- `Version 2`, `2`, `v2`, and `version-2` remain pinned to `version-2.8`

---

# SDAC Bot Version 2.8.4 Experimental

Date: 2026-06-29

Version 2.8.4 is an experimental operations and game-library build.

Included:

- Discord backup setup flow with `/backupguide`, `/backupsetup`,
  `/backupnow`, and `/backupstatus`
- per-server zip backup archives with SHA256 sidecars and rclone upload support
- Ubuntu backup prerequisite installer for rclone, zip, unzip, and certificates
- dashboard admin login recovery helper at `scripts/reset_admin_login.py`
- scheduled saved-library games through `/schedulegame`, `/scheduledgames`, and
  `/cancelscheduledgame`
- guessing streak achievements saved to the database and shown on the public
  achievements page
- Game Library pack, tag, notes, and enabled-for-picker metadata
- admin notification digests with `/setdigest`
- `/setupchecklist` production-readiness summary
- standard moderation reason presets for `/removesubmission`
- dashboard Server Health Cards page at `/admin/server-health`
- release checklist helper at `scripts/release_checklist.sh`
- README updates for backup setup, login recovery, new slash commands, and
  dashboard pages

Release channel:

- `version-2.8.4` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.8.3 Experimental

Date: 2026-06-28

Version 2.8.3 is an experimental command-discovery build.

Included:

- new `/commands` public slash command for regular user commands
- new `/admincommands` admin-only slash command for SDAC admin commands
- command help automatically splits long admin command output into safe
  Discord-sized messages
- README command directory now separates Discord user commands from Discord
  admin commands

Release channel:

- `version-2.8.3` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.8.2 Experimental

Date: 2026-06-28

Version 2.8.2 is an experimental operations-safety build for validating the
next production admin workflow.

Included:

- `/repository` Discord admin command showing the configured user/fork repo and
  the original upstream repo
- schema v11 with pending admin approvals, media quarantine, and monthly digest
  run tracking
- `/admin/install-doctor` for setup, permissions, updater, Nginx, Certbot,
  database, and heartbeat checks
- `/admin/approvals` for two-admin review of dangerous actions
- `/admin/owner-portal` for a compact per-server operations overview
- media quarantine controls on submissions and the media cleanup page
- SQLite optimize action on Maintenance
- config import diff preview before replacing a server config
- permission drift monitor for configured Discord channels
- monthly restore drills and monthly digest posts
- public read-only JSON endpoints for stats, servers, leaderboards, and server
  summaries
- bot/dashboard instance IDs in status pages and health JSON
- release page guidance for official, experimental, and explicit-version
  update channels
- README updates for the new commands, pages, APIs, and exact release example

Release channel:

- `version-2.8.2` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.8.1 Experimental

Date: 2026-06-24

Version 2.8.1 is an experimental production-usability build layered on top of
the official Version 2.8 release.

Included:

- public `/about` bot landing page with setup summary and invite helper
- `/admin/releases` release-channel page showing installed, official, and
  experimental release status plus update/rollback commands
- automatic post-update health summary in the Ubuntu updater
- `sdac-update rollback` for restoring the latest deploy snapshot
- dashboard rollback queue action on the Maintenance page
- storage forecast table on Maintenance and in admin health JSON
- `/admin/monthly-report` with monthly top submissions, top guessers, activity
  totals, and CSV export
- `/export/monthly-report.csv` for monthly report downloads
- `/admin/audit` alias for the existing audit log
- onboarding setup template table for common server styles
- clearer `/repairpermissions` preview with scopes and permission integer
- production check script now reports all failed checks before exiting
- Windows updater now runs a local dashboard health check after updates and
  explains that rollback is Linux-only
- README updates for the new pages, rollback command, updater health checks,
  and report export

Release channel:

- `version-2.8.1` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.8 Official

Date: 2026-06-24

Version 2.8 is an official release. It promotes the 2.7 experimental line into
the stable Version 2 channel with production hosting, media lifecycle,
per-server backup, privacy, and operations improvements.

Included:

- optional Discord OAuth dashboard login and per-server admin scoping
- emergency `/sdacpanic` pause/resume command
- dashboard analytics, public stats, production health score, and support
  bundle tooling
- optional PostgreSQL runtime mode and SQLite-to-Postgres export helper
- Docker, Docker Compose, systemd, Nginx, and updater improvements
- per-server upload, game, storage, moderation, and backup controls
- per-server rclone backup targets with public media URL support
- generated image thumbnails, optional image compression, remote-original
  gallery badges, and local original retention/pruning controls
- old-history archiving that preserves monthly top 10 snapshots
- `/my-submissions`, `/me`, and better public gallery/user usability
- schema v10 with background jobs, media fingerprints, and privacy action logs
- `/admin/jobs` for long-running maintenance work
- `/admin/privacy` for per-server user data export/delete requests
- per-server config export/import from dashboard Settings
- duplicate media detection and anti-spam review scoring
- admin-visible spam score badges on gallery submissions
- on-demand media restore buttons for pruned remote originals
- public server-owner setup guide at `/setup-guide`
- new Discord `/repairpermissions` helper with missing-permission summary and
  bot re-authorization link
- mobile layout improvements across key dashboard pages
- refreshed README, permissions guide, release notes, installer defaults,
  release assets, and server copy

Release channel:

- `version-2.8` is this official build
- `latest-official` points to this build
- `Version 2`, `2`, `v2`, and `version-2` resolve to this official channel
- `latest-experimental` remains available for future test builds

---

# SDAC Bot Version 2.7.4 Experimental

Date: 2026-06-23

Version 2.7.4 is an experimental operations and multi-server usability build.

Included:

- schema v10 with background jobs, media fingerprints, and privacy action logs
- dashboard background job queue plus `/admin/jobs`
- long-running thumbnail generation, media pruning, media restore, history
  archive, and duplicate-index rebuild actions now run as background jobs
- per-server config export/import from dashboard Settings
- per-server user privacy export/delete tools under `/admin/privacy`
- duplicate media detection and anti-spam review scoring for submissions
- admin-visible spam score badges on gallery submissions
- on-demand media restore buttons for pruned remote originals
- public server-owner setup guide at `/setup-guide`
- new Discord `/repairpermissions` helper with missing-permission summary and
  bot re-authorization link
- mobile layout improvements for Settings, Jobs, Privacy, and Media pages
- README and release docs updated for the new pages and command

Release channel:

- `version-2.7.4` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.7.3 Experimental

Date: 2026-06-23

Version 2.7.3 is an experimental storage and usability build.

Included:

- generated WebP thumbnails for images when Pillow is installed
- lightweight public gallery image loading with thumbnail-first previews
- optional image compression controls for JPEG/PNG/WebP uploads
- `/submit` guidance showing accepted media, file limits, storage remaining,
  compression status, and retention behavior
- per-server storage dashboard under `/admin/media`
- backup health badges, prune buttons, and rclone restore buttons for each
  server with a configured backup remote
- automatic cleanup of old local originals after successful per-server backup
  and public media URL setup, while keeping thumbnails local
- manual dashboard action to generate missing thumbnails for older uploads
- `/my-submissions` and `/me` page for users to find their public submissions
- old-history archive actions in Maintenance that preserve monthly top 10
  snapshots before optional live-row removal
- `scripts/archive_old_history.py` and `scripts/restore_guild_media_rclone.sh`
- updated installer defaults, requirements, README, and release assets

Release channel:

- `version-2.7.3` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.7.2 Experimental

Date: 2026-06-23

Version 2.7.2 is an experimental per-server backup build.

Included:

- per-server external backup settings in `config.json`
- new `/setserverbackup` and `/serverbackupstatus` Discord admin commands
- dashboard Settings fields for each guild's backup remote, public media URL,
  backup includes, and local media cleanup switch
- Maintenance page status table for per-server backup targets
- `scripts/backup_guild_offsite.sh` for guild-scoped config/database exports,
  guild media rclone copies, status recording, and optional local guild media
  cleanup after successful backup
- per-guild public media URL support for dashboard media links
- installer payload and README updates for the new backup workflow

Release channel:

- `version-2.7.2` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.7.1 Experimental

Date: 2026-06-23

Version 2.7.1 is an experimental production-readiness build.

Included:

- experimental PostgreSQL runtime mode with `SDAC_DATABASE_URL`
- optional cloud media URL prefix with `SDAC_MEDIA_PUBLIC_BASE_URL`
- rclone media mirror script for cloud buckets/drives
- per-server limits for upload size, monthly submissions, active games, and storage
- content moderation settings for blocked words, media types, new-user approval,
  and spoiler approval
- game reuse cooldown/default auto-hint settings
- `/setlimit`, `/setmoderation`, `/setgamesettings`, and `/supportbundle`
- public `/stats` page
- admin `/admin/production-health` score page
- support bundle shell script for logs/config/service diagnostics
- offsite backup guidance with free options: Google Drive, Mega, Backblaze B2
  free allowance, another VPS/SSH target, or encrypted config-only GitHub storage
- release CI checks for the new commands and production-health/stats routes

Release channel:

- `version-2.7.1` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.7.0 Experimental

Date: 2026-06-23

Version 2.7.0 is an experimental hosting, security, and operations build.

Included:

- optional Discord OAuth dashboard login
- per-server dashboard admin scoping for OAuth and named dashboard users
- `/sdacpanic` emergency pause/resume command for submissions, games, and guesses
- dashboard emergency pause controls in per-guild settings
- game answer history tracking for manual and library-started games
- analytics page with submission totals, monthly volume, categories, submitters,
  active games, and recent answers
- media cleanup page for orphaned, missing, and oversized media
- configurable runtime paths for DB, config, media, backups, and bot heartbeat
- Dockerfile and Docker Compose hosting option
- optional PostgreSQL compose service plus SQLite-to-Postgres export tool
- stronger release CI smoke tests for commands, migrations, dashboard routes,
  Docker build, installer line endings, and the Postgres export tool
- mobile layout improvements on key dashboard pages
- README, `.env.example`, and PostgreSQL guide updates

Release channel:

- `version-2.7.0` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files

---

# SDAC Bot Version 2.6.2 Experimental

Date: 2026-06-21

Version 2.6.2 is an experimental operations and admin-control build.

Included:

- role-based dashboard admin accounts for moderator, admin, and owner access
- dashboard owner tools to create, update, and disable named admin users
- `/setnotification` plus dashboard notification routing for system errors,
  backup/restore failures, storage warnings, repost delete failures, and stale
  heartbeat warnings
- saved setup-test and `/diagnose` reports on the onboarding page
- `/diagnose` runtime checks for database, folders, channels, permissions,
  command sync, public URL, release, and token configuration
- website game-library edit forms with media replacement support
- moderation bulk report review and submission review flags
- game seasons page with top 10 per-season leaderboards and archived winners
- backup checksums and restore-test badges on settings and maintenance pages
- onboarding invite-link helper using `SDAC_BOT_CLIENT_ID` and
  `SDAC_BOT_PERMISSIONS`
- README and environment example updates for the new commands and settings

Release channel:

- `version-2.6.2` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files

---

# SDAC Bot Version 2.6.1 Experimental

Date: 2026-06-21

Version 2.6.1 is an experimental build focused on easier setup, safer
operations, and richer multi-server administration.

Included:

- setup presets in the Discord `/setup` wizard
- full `/setuptest` setup validation for database, writable folders,
  configured channels, permissions, command sync, and public URL/domain hints
- per-server branding through `/setbranding` and the dashboard settings page
- new-server welcome message that tells admins to run `/setup`
- bot heartbeat file surfaced on `/admin/maintenance` and `/admin/health`
- rolling `config.json` backups before config writes
- dashboard action to restore the latest config backup
- website game-library CSV import for answer drafts
- `/startlibrarygame` category filter and random-item option
- installer first-run prompts for public dashboard URL/domain and server label
- README command directory updates for the new commands and pages

Release channel:

- `version-2.6.1` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files

---

# SDAC Bot Version 2.6 Official

Date: 2026-06-21

Version 2.6 is an official release. It promotes the recent website-managed
guessing-game library, admin onboarding fix, and Discord-native setup wizard.

Included:

- website-managed guessing-game library at
  `/admin/game-library?key=ImTheBestAdmin`
- reusable game media, prompts, answers, aliases, categories, custom hints, and
  automatic hint timing
- `/startlibrarygame #channel item_id` for starting saved website library items
  from Discord
- `/setup` admin command with a three-page Discord setup wizard
- `/setupstatus` command for a quick setup checklist
- role selector for SDAC admin access
- channel selectors for submit, category, approval, weekly top, game summary,
  and error channels
- category-name modal after choosing a category repost channel
- timezone modal and weekly schedule modal
- feature-toggle select for per-server features
- built-in permission check from the final wizard page
- `/admin/onboarding` template fix for the setup checklist
- dashboard onboarding quick setup commands now point admins to `/setup`
- Linux and Windows single-file installers
- standalone Ubuntu and Windows update assets

Release channel:

- `version-2.6` is this official build
- `latest-official` points to this build
- `Version 2`, `2`, `v2`, and `version-2` resolve to this official channel

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files

---

# SDAC Bot Version 2.5.3 Experimental

Date: 2026-06-21

Version 2.5.3 adds a Discord-native setup wizard to streamline new server
onboarding.

Included:

- new `/setup` admin command with a three-page Discord setup wizard
- new `/setupstatus` command for a quick setup checklist
- role selector for SDAC admin access
- channel selectors for submit, category, approval, weekly top, game summary,
  and error channels
- category-name modal after choosing a category repost channel
- timezone modal and weekly schedule modal
- feature-toggle select for per-server features
- built-in permission check from the final wizard page
- dashboard onboarding quick setup commands now point admins to `/setup`
- setup actions write to the same `config.json` fields as the existing direct
  slash commands and record admin audit events

Release channel:

- `version-2.5.3` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.5.2 Experimental

Date: 2026-06-21

Version 2.5.2 is an experimental hotfix for the admin onboarding page.

Included:

- fixes `/admin/onboarding` failing with `TypeError:
  'builtin_function_or_method' object is not iterable`
- changes the onboarding template to read the server setup checklist with
  bracket access so Jinja does not confuse the `"items"` list with
  `dict.items`

Release channel:

- `version-2.5.2` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

---

# SDAC Bot Version 2.5.1 Experimental

Date: 2026-06-21

Version 2.5.1 is an experimental build for testing website-managed guessing
games.

Included:

- new `guess_library_items` database table and schema migration
- admin dashboard page at `/admin/game-library?key=ImTheBestAdmin`
- website uploads for reusable guessing-game media, prompts, answers, aliases,
  categories, custom hints, and automatic hint timing
- enable, disable, and delete actions for saved library items
- new `/startlibrarygame #channel item_id` Discord admin command
- `item_id` `0` starts the next unused active library item for that server
- active games copy the saved library media before posting, so the reusable
  website upload is not removed when an active game is replaced or cleaned up

Release channel:

- `version-2.5.1` is this experimental build
- `latest-experimental` points to this build
- `latest-official` remains on the latest official Version 2 release

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files

---

# SDAC Bot Version 2.5 Official

Date: 2026-06-19

Version 2.5 is an official release. It promotes the recent multi-server
feature work and updates GitHub release/update defaults for the new repository
owner, `BaytaeTistear`.

Included:

- GitHub release/update defaults now use `BaytaeTistear/SDAC-Bot`
- per-server feature toggles for submissions, approval queues, guessing games,
  weekly posts, public gallery visibility, and cross-server rankings
- guessing-game answer aliases using `|`
- generated hints, manual `/revealhint`, and optional automatic hints
- public user profiles
- public submission report form and admin report review queue
- audit filters for actor and date range
- maintenance release-channel display
- admin backup download links
- onboarding setup health score and quick setup wizard
- Linux and Windows updaters retain the Version 2/latest/exact-version aliases
- Linux single-file installer
- Windows single-file installer
- standalone Ubuntu updater release asset
- standalone Windows updater release asset

Release channel:

- `version-2.5` is this official build
- `latest-official` points to this build
- `Version 2`, `2`, `v2`, and `version-2` resolve to this official channel

Not included:

- Discord token or `.env`
- SQLite database files such as `sdac.db`
- `media/` uploads
- `backups/`
- `venv/` or Python cache files


