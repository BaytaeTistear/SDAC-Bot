# Sana-Chan Bot

Current official backend: **4.5.0**. Current experimental backend: **4.10.12**: backups and other slow jobs run in the background, so Sana answers role panel clicks in time. 4.10.11 made emojis optional on reaction role panels that use buttons or a dropdown. 4.10.10 made the Users page show one short row per account, which opens to show its controls. 4.10.9 gave the Sana-Chan dashboard a checkbox for each feature and one Apply button. 4.10.8 made page 3 of the Discord setup wizard open again, with features sorted into groups. 4.10.7 brought `/repairpermissions` back to Discord's command list, where it checks every channel you set up. 4.10.6 made the permission alert say which channel has a problem and how to fix it, and `/sana` runs the check itself. 4.10.5 added a Bot Servers page where the site owner can remove Sana from any server. 4.10.4 made roles, channels and members searchable on Levels & Activity. 4.10.3 made long role and channel lists on Sana's pages searchable. 4.10.2 moved the plugin groups so they sit inside the sidebar's Sana-Chan section. 4.10.1 added optional plugins such as tickets, social alerts, giveaways, economy and temporary channels, with a switch for each plugin, option and slash command. 4.10.0 added an Essentials section on the website with welcome messages, a welcome channel, a moderator with `/mod` commands, achievements, starboards and a honeypot. 4.9.0 added a Sana-Chan section on the website with a dashboard, no-code Bot Maker, leaderboard address, personalizer, settings, Premium and emojis. 4.8.15 added a mod action log (`/modlog` or the Mod Actions page) that warns before the same action is logged on a member twice. 4.8.4 added opt-in moderator alerts by DM for bans, timeouts and other events, each chosen separately with `/modalerts` or on the Event Log page. 4.8.3 improved reaction roles. 4.8.2 clearly marked no-XP channels and roles. 4.8.1 made the Levels & XP settings page easier. 4.8.0 added XP for voice chat, rank card colours and backgrounds with `/rankcolor`, monthly or quarterly seasons, undo for XP changes, season ends and the MEE6 import, and `bot.py` split into smaller files. 4.7.0 added picture rank cards, `/xp` for admins, XP bonuses for roles and warnings for level roles Sana can't give. 4.6.0 added levels and XP with a one-time MEE6 import, level roles, activity streaks, member of the week, server anniversaries, and a Services page to turn each service on or off.

## One-Line Linux Install

Run this as the account that should own the bot files:

```bash
bash -c "$(curl --proto '=https' --tlsv1.2 -fsSL https://github.com/BaytaeTistear/SDAC-Bot/releases/download/latest-experimental/sana-install)"
```

The bootstrap downloads the full installer, verifies its SHA-256 checksum, installs into the current account's home directory (or the Ubuntu account when present), and prompts for the Discord token and initial full-access website account. Existing configuration, database, media, backups, and environment files are preserved when reinstalling into the same path.

### Move the Bot to Another Server

On the old Ubuntu server, create one passphrase-protected recovery file containing the deployed code snapshot, configuration, a consistent SQLite snapshot, uploaded media, and environment secrets:

```bash
sudo bash /home/ubuntu/discord-screenshot-bot/scripts/create_recovery_bundle.sh
```

Copy the resulting `.tar.gz.enc` file to the new host, then install and restore in one step:

```bash
SANA_RECOVERY_BUNDLE="$HOME/sana-recovery-YYYYMMDD-HHMMSS.tar.gz.enc" bash -c "$(curl --proto '=https' --tlsv1.2 -fsSL https://github.com/BaytaeTistear/SDAC-Bot/releases/download/latest-experimental/sana-install)"
```

The installer prompts for the bundle passphrase, restores the captured code and data, and starts Sana-Chan. Use a clean target path. See [HOSTING.md](HOSTING.md#move-to-a-new-server-with-one-recovery-file) for transfer and DNS/TLS details. PostgreSQL deployments need `pg_dump` instead of this SQLite bundle.

Sana-Chan Bot is a Discord media submission and guessing-game system with a web dashboard. Discord users submit images, audio, or video through `/submit`. Admins configure categories, review pending submissions, run guessing games, and view submissions, votes, leaderboards, maintenance status, and moderation history from the dashboard.

## What It Does

- Guided Discord `/submit` flow with category, media/text, and confirmation
- Admin category and channel setup through slash commands
- Optional approval queue before media is reposted
- Public web gallery with sorting by newest, votes, and month
- Preserved monthly top 10 submission snapshots
- Guessing games started by admins with `/startgame`
- Website-managed guessing-game library for reusable media, answers, aliases,
  prompts, categories, and hints
- Game-library packs, tags, admin notes, enable/disable controls, and bulk CSV
  import for answer drafts
- Library game randomizer and category filter for `/startlibrarygame`
- Scheduled library games with auto-close support through `/schedulegame`
- Answer aliases, generated hints, automatic hints, `/guess` scoring,
  wrong-guess cooldowns, and monthly leaderboards
- Guessing-game streak achievements and public achievement award history
- Cross-server dashboard filtering and cross-server guessing rankings
- Per-server feature toggles for submissions, approval queues, guessing games,
  weekly posts, public gallery visibility, and cross-server rankings
- Per-server dashboard branding with display name, accent color, and logo URL
- Role-based dashboard admin login on top of the admin key
- Public dashboard account registration with email, optional username, and
  hashed password storage
- Dashboard admin promotion controls for user, trusted, moderator, admin, and
  owner roles
- Consistent admin sidebar navigation across dashboard pages
- Server Owner theme and layout editors for shared colors, background images,
  content width, sidebar width, spacing, card radius, and dashboard density
- Optional Discord OAuth dashboard login with per-server admin scoping
- MyAnimeList OAuth account connection with encrypted refresh tokens, manual
  re-sync, and authenticated Anime/Manga list import
- AniList OAuth account connection with encrypted long-lived tokens, manual
  re-sync, authenticated Anime/Manga import, and portable JSON list export
- Admin alert routing for system errors, backup/restore failures, storage
  warnings, repost deletion failures, and stale bot heartbeat warnings
- Public user profiles and submission reports
- Moderation queue bulk review and submission review flags
- Media cleanup dashboard for orphaned, missing, and oversized media
- Media quarantine controls for suspicious/problem submissions
- Background job queue and Jobs page for long-running maintenance actions
- Two-admin approval queue for dangerous admin actions
- Duplicate media fingerprinting with admin-visible anti-spam review scores
- Lightweight gallery mode with generated thumbnails and remote-original badges
- Media lifecycle controls for local original retention, thumbnail size, image
  compression, backed-up original pruning, and old-history archives
- Submission/game analytics dashboard with recent game answer history
- Monthly admin report page and CSV export for top submissions, guessers,
  votes, and activity
- Maintenance page for backups, backup downloads, release status, restore tests,
  backup checksums, storage warnings, config backup restore, bot heartbeat
  status, storage forecast, rollback queueing, and health
- Install Doctor, owner portal, config import diff preview, SQLite optimize,
  monthly restore drills, permission drift alerts, and monthly digest posts
- Admin Optimization dashboard with performance presets, notification presets,
  storage forecasts, cache metrics, queued maintenance, and watchdog status
- Server Health Cards page for quick per-server setup, storage, backup, game,
  library, and achievement status
- Release channel dashboard for installed, official, and experimental versions,
  with release-announcement notification testing
- Moderation page for pending submissions, public reports, and recent decisions
- Admin audit log under `/audit` and `/admin/audit`
- Admin Privacy page for per-server user data export/delete requests
- Per-server config export/import from dashboard Settings
- Public bot landing page at `/about`
- Public setup guide for server owners at `/setup-guide`
- Onboarding page with setup health scores, saved setup-test reports, invite
  link helper, setup templates, and quick setup commands
- Discord-native `/setup` wizard with presets, permission checks, and full
  setup test
- `/diagnose` self-checks for database, folders, channels, permissions, bot
  runtime state, public URL, and command sync
- `/repository` shows the configured user/fork GitHub repo and the original
  upstream repo
- Website-managed guessing-game seasons with top 10 leaderboard snapshots
- Emergency `/sanapause` pause/resume command for submissions and games
- Per-server limits for file size, monthly submissions, active games, and storage
- Content moderation controls for blocked words, allowed media types, new-user
  approval, and spoiler approval
- Public stats page, production health score page, and support bundle helper
- Optional cloud media mirror support through `SDAC_MEDIA_PUBLIC_BASE_URL`
  plus `scripts/sync_media_rclone.sh`
- Per-server rclone backup targets with optional public media URL prefixes,
  guild-scoped database exports, zip backup archives, and opt-in local guild
  media cleanup
- Discord backup setup commands for Google Drive, OneDrive, Dropbox, Mega, S3,
  Backblaze B2, Box, and SFTP through rclone
- Per-server storage dashboard with restore/prune buttons and backup health
  badges
- Docker and Docker Compose files for easier self-hosting
- PostgreSQL export tooling and experimental `SDAC_DATABASE_URL` runtime mode
- New-server welcome message that points admins to `/setup`
- Ubuntu systemd service templates and Nginx helper scripts
- CLI dashboard account management with `scripts/reset_admin_login.py`
- Backup prerequisite and release checklist helpers under `scripts/`
- Linux and Windows single-file installers from GitHub Releases

## Main Files

- `bot.py` - Discord bot and slash commands
- `dashboard.py` - Flask dashboard
- `config.py` - environment loading
- `database_schema.py` - every database table, column and index, in one place
- `database_migrations.py` - numbered upgrade steps for existing databases
- `settings_store.py` - server settings stored in the database (export/import from the command line)
- `database_backend.py` - SQLite default backend plus experimental Postgres mode
- `config.json` - read-only copy of the settings, rewritten after every change (imported into the database once when updating from 4.5.2 or older)
- `sdac.db` - production SQLite database, not included in releases
- `media/` - uploaded media, not included in releases
- `scripts/` - install, update, backup, restore, and production helpers
- `systemd/` - Ubuntu service templates
- `nginx/` - dashboard reverse-proxy template
- `Dockerfile` and `docker-compose.yml` - container hosting option

## Command Directory

### One-Time Updater Install

Install the `sana-update` command once. The latest installer also installs
this command automatically.

```bash
cd /tmp
rm -f Sana-Chan-Ubuntu-Update.sh
gh release download latest-official \
  --repo BaytaeTistear/SDAC-Bot \
  --pattern Sana-Chan-Ubuntu-Update.sh \
  --dir /tmp
chmod +x Sana-Chan-Ubuntu-Update.sh

SDAC_APP_DIR=/home/ubuntu/discord-screenshot-bot \
SDAC_APP_USER=ubuntu \
SDAC_ENV_FILE=/etc/sdac-bot/sdac.env \
SDAC_DOMAIN=sanachan.bot.nu \
./Sana-Chan-Ubuntu-Update.sh --install-command
```

### One-Command Ubuntu Updates

After `sana-update` is installed, future updates are one command:

```bash
sana-update latest-official
```

Stable Version 3 alias:

```bash
sana-update "Version 3"
```

Stable Version 2 alias, pinned to the last Version 2 official release:

```bash
sana-update "Version 2"
```

Experimental channel:

```bash
sana-update latest-experimental
```

Explicit numbered release:

```bash
sana-update 3.0
```

Optional checks:

```bash
SDAC_RUN_RESTORE_TEST=1 SDAC_RUN_PRODUCTION_CHECK=1 sana-update latest-official
```

The updater always restarts both SDAC services and runs a post-update health
summary for bot service status, dashboard service status, database migration,
local dashboard health, optional public HTTPS health, and Nginx when present.

The updater also accepts `latest`, `official`, `3`, `v3`, `version-3`, `2`,
`v2`, `version-2`, `experimental`, `expirimental`, and
`latest-expirimental` as aliases. `Version 3` resolves to the current official
channel. `Version 2` remains pinned to the last official Version 2 release.
Exact versions like `2.8` or `3.0` resolve to that specific `version-*`
release.

If an older install says `/etc/sdac-bot/update.env: Permission denied`, fix the
updater defaults file once:

```bash
sudo chmod 644 /etc/sdac-bot/update.env
```

### New Ubuntu Install

```bash
cd /home/ubuntu/discord-screenshot-bot
bash scripts/install_ubuntu.sh
```

The installer prompts for an initial dashboard owner username and password, then
stores that account in the database with a hashed password. The old default
`owner` / `TheOnePieceIsReal` style fallback is not used.

Dedicated service user:

```bash
cd /home/ubuntu/discord-screenshot-bot
SDAC_APP_USER=sdac SDAC_CREATE_APP_USER=1 bash scripts/install_ubuntu.sh
```

### Dashboard Account Management

Create or reset an owner from the server shell:

```bash
cd /home/ubuntu/discord-screenshot-bot
venv/bin/python scripts/reset_admin_login.py --username owner --role owner
```

Create an admin with an email:

```bash
venv/bin/python scripts/reset_admin_login.py \
  --username alex \
  --email alex@example.com \
  --discord-user-id 123456789012345678 \
  --role admin
```

The Discord user ID link is optional, but it lets `/me` and the dashboard
account page automatically show that user's submissions after login.

List, disable, enable, or delete accounts:

```bash
venv/bin/python scripts/reset_admin_login.py --list
venv/bin/python scripts/reset_admin_login.py --username alex --disable
venv/bin/python scripts/reset_admin_login.py --username alex --enable
venv/bin/python scripts/reset_admin_login.py --username alex --delete
```

Remove legacy default dashboard usernames:

```bash
venv/bin/python scripts/reset_admin_login.py --delete-defaults
```

### Local Ubuntu Update

Use this after manually uploading files from the local `server/` folder:

```bash
cd /home/ubuntu/discord-screenshot-bot
bash scripts/update_ubuntu.sh
```

### Services

```bash
sudo systemctl daemon-reload
sudo systemctl restart sdac-bot
sudo systemctl restart sdac-dashboard
sudo systemctl status sdac-bot --no-pager
sudo systemctl status sdac-dashboard --no-pager
```

### Logs

```bash
journalctl -u sdac-bot -n 80 --no-pager
journalctl -u sdac-dashboard -n 80 --no-pager
journalctl -u nginx -n 80 --no-pager
```

### Health Checks

```bash
curl http://127.0.0.1:5000/health
curl -I https://sanachan.bot.nu/health
```

Admin JSON health:

```text
https://sanachan.bot.nu/admin/health
```

Human-friendly maintenance page:

```text
https://sanachan.bot.nu/admin/maintenance
```

### Nginx And HTTPS

```bash
cd /home/ubuntu/discord-screenshot-bot
SDAC_DOMAIN=sanachan.bot.nu bash scripts/install_nginx_site.sh
sudo certbot --nginx -d sanachan.bot.nu --cert-name sanachan.bot.nu --key-type rsa
sudo certbot renew --dry-run
```

### Backups And Restore Tests

```bash
cd /home/ubuntu/discord-screenshot-bot
bash scripts/test_restore.sh
```

Specific backup:

```bash
bash scripts/test_restore.sh /home/ubuntu/discord-screenshot-bot/backups/sdac-BACKUP.db
```

Free offsite backup options that work well with `scripts/backup_offsite.sh`:

- Google Drive via `rclone`
- Mega via `rclone`
- Backblaze B2 free allowance
- Another VPS or home server over SSH/rsync
- Encrypted config-only archives in a private GitHub release

Example offsite backup:

```bash
sudo apt install rclone
rclone config
SDAC_RCLONE_REMOTE=drive:sdac-backups bash scripts/backup_offsite.sh
```

Mirror media to a cloud/public bucket:

```bash
SDAC_MEDIA_RCLONE_REMOTE=drive:sdac-media bash scripts/sync_media_rclone.sh
```

If the mirrored media has a public URL prefix, set:

```text
SANA_MEDIA_PUBLIC_BASE_URL=https://cdn.example.com/sana-media
```

Per-server alternate backups:

```bash
# First set the remote from Discord:
# /setserverbackup true drive:sana/server-123 https://cdn.example.com/sana/server-123 true true false

# Then run the guild backup from the host:
SDAC_GUILD_ID=123456789 bash scripts/backup_guild_offsite.sh
```

`scripts/backup_guild_offsite.sh` reads the guild's `external_backup` settings
from `config.json`, exports only that guild's config/database rows, copies only
that guild's `media/<guild_id>` folder, and records the last status back into
the same guild config. If `delete_local_media_after_success` is enabled, local
media for that guild is pruned only after rclone finishes successfully. Keep
that option disabled unless the remote media is also reachable through a public
URL or you are comfortable restoring media manually.

Restore one server's media from its configured rclone remote:

```bash
SDAC_GUILD_ID=123456789 bash scripts/restore_guild_media_rclone.sh
```

Archive old full submission history while preserving monthly top 10 snapshots:

```bash
venv/bin/python scripts/archive_old_history.py --months 18
```

Archive and remove exported full rows from the live `submissions` table:

```bash
venv/bin/python scripts/archive_old_history.py --months 18 --delete-exported
```

The dashboard also exposes these operations under:

```text
/admin/media
/admin/maintenance
/my-submissions
```

### Database Migrations

```bash
cd /home/ubuntu/discord-screenshot-bot
venv/bin/python scripts/migrate_database.py --db sdac.db
```

### PostgreSQL

SQLite remains the live default database. Version 2.7.1 adds experimental
runtime support behind `SDAC_DATABASE_URL`; test it before production. To test a
PostgreSQL migration:

```bash
docker compose --profile postgres up -d postgres
venv/bin/python scripts/export_sqlite_to_postgres.py \
  --sqlite sdac.db \
  --database-url "postgresql://sdac:sdac-change-me@localhost:5432/sdac" \
  --drop-existing
```

### Docker

```bash
cp .env.example .env
docker compose up -d --build dashboard bot
```

The compose file stores runtime data in a named `sdac-data` volume and keeps
the app image separate from uploaded media, backups, and `sdac.db`.

### Production Check

```bash
cd /home/ubuntu/discord-screenshot-bot
SDAC_DOMAIN=sanachan.bot.nu bash scripts/check_production.sh
```

Include Certbot dry-run:

```bash
SDAC_DOMAIN=sanachan.bot.nu SDAC_RUN_CERTBOT_DRY_RUN=1 bash scripts/check_production.sh
```

Create a one-command support bundle:

```bash
bash scripts/support_bundle.sh
```

### Backup Prerequisites And Zip Archives

Install backup tools on Ubuntu:

```bash
cd /home/ubuntu/discord-screenshot-bot
sudo bash scripts/install_backup_prereqs.sh
```

Then configure the provider in Discord:

```text
/backupguide provider:Google Drive
/backupsetup provider:Google Drive remote:drive:sdac/server
/backupnow upload:true
```

Per-server host backup script:

```bash
SDAC_GUILD_ID=123456789 bash scripts/backup_guild_offsite.sh
```

The backup script creates metadata exports, optional media backups, and a zip
archive under `backups/guild-offsite/GUILD_ID/archives/`, then uploads the zip
to `REMOTE/archives` when rclone is configured.

### Dashboard Login Recovery

Users and admins who forgot their password can click **Forgot your password?** on `/account/login` or `/admin/login`. Sana emails a reset link to the email on file for that account. The link works once and expires after 30 minutes. Asking for a new link cancels the old one, and each account gets at most three links an hour.

- The page gives the same answer whether or not an account matched, so it can't be used to check which usernames or emails exist.
- Accounts with no email on file, and disabled accounts, get no email. The bot owner can reset those with the command below.
- After a reset, every other browser signed in to that account is signed out, and the email counts as verified.
- It needs SMTP email (`SANA_SMTP_*`). Set `SANA_PUBLIC_URL` too, so reset links always use your real dashboard address and not the address the request came in on.

Reset or create a dashboard owner from the server shell:

```bash
cd /home/ubuntu/discord-screenshot-bot
source venv/bin/activate
python scripts/reset_admin_login.py --username owner --role owner
```

Run a release sanity checklist before promoting an experimental build:

```bash
bash scripts/release_checklist.sh
```

### Rollback

```bash
sudo sana-update rollback
```

Specific deploy snapshot:

```bash
cd /home/ubuntu/discord-screenshot-bot
bash scripts/rollback_ubuntu.sh /home/ubuntu/discord-screenshot-bot/deploy-backups/SNAPSHOT-NAME
```

### Discord Commands

By default SDAC syncs only the mobile-friendly main commands. Everything else is routed through `/sana` panels and submenus.

```text
/sana
/submit
/guess guess
/hint
/eventlog [channel]
/modalerts
```

`/eventlog` is admin-only: Discord shows it to members with Manage Server, and Sana also requires Administrator or a Sana admin role. `/modalerts` is for moderators: Discord shows it to members with Timeout Members.

`/sana` is always the fallback control center. Server owners can also set an optional server-specific launcher such as `/pepo` from `/sana` -> Setup -> Command Name, or from the setup wizard's final page. During setup, owners are prompted to optionally set the bot's server nickname from `/sana` -> Setup -> Bot Name; leaving the name blank resets it to the bot's global username. Bot Owners are also prompted to optionally change the global bot image from `/sana` -> Setup -> Bot Image with an HTTPS image URL, or from the dashboard Settings page by upload or URL. The bot needs Manage Nicknames and a high enough role to apply server nicknames; global username and image changes may be rate limited by Discord. Run `/sana` -> Setup -> Sync Commands after changing the alias or if Discord still shows old duplicate commands. Discord may take a minute to show or remove commands after sync.

Set `SANA_SIMPLIFIED_COMMANDS=0` before bot startup if you temporarily need the legacy direct slash-command list. Set `SDAC_ENABLE_ANIME_COMMANDS=0` before startup to hide the experimental Anime Activities actions from `/sana` and legacy mode.

Project links are also available inside the `/sana` panel:

- GitHub: https://github.com/BaytaeTistear/SDAC-Bot
- Wiki: https://github.com/BaytaeTistear/SDAC-Bot/wiki

### Admin Actions

Admins should start with `/sana`. The panel opens button-based menus for setup, command launcher naming, setup status, setup tests, diagnostics, backups, moderation, and advanced help.### Server Owner Quick Setup

1. Invite Sana-Chan with the bot and application command scopes.
2. Run `/sana` in Discord and open Setup.
3. Pick the admin role, submit channel, category repost channels, and optional approval channel.
4. On the final setup page, optionally set a server command name like `/pepo`.
5. Use Sync Commands if Discord still shows old duplicate commands or the new alias has not appeared.
6. Run the setup test and check Bot Owner Home after updates for restart warnings.

### Quote Status Notifications

Website quote submissions are available at `/quotes`, and moderators review them at `/admin/quotes`. Discord-linked submitters receive private DM updates when a quote is submitted, approved, or rejected. Website submitters can also provide an optional email address; configure the `SANA_SMTP_*` environment variables to enable private email updates.

Email notifications require a verified account email and explicit opt-in from the account page. Users can independently disable email or Discord DM updates. The signed-in `/my-submissions` portal combines private status and reviewer notes for media, quotes, events, and meetups. Administrators can retry eligible failed deliveries up to three times from the Notification Center.

### Events And Meetups

Users can submit guided event and meetup forms with `/createevent` and `/createmeetup`, or use the Events and Meetups pages on the dashboard. Submissions go to moderator review. A submitter can choose up to five reminder times; web times use the browser's local time, while Discord commands accept ISO times with an explicit zone such as `2026-11-15T18:00-08:00`. Sana posts reminders only after approval, at the selected times, and cancels queued reminders if the listing is rejected or deleted.

### Server Event Log

Sana keeps a Mee6-style log of what happens in each server: message edits (before and after), message deletions and bulk deletions, joins and leaves, kicks, bans, unbans, timeouts, nickname and role changes, and channel, role and invite changes. Where Discord's audit log has an entry, the log shows who did it and the reason they gave. Events are saved in `sdac.db` (table `discord_event_log`) and deleted after the `audit_retention_days` limit, like the rest of the audit history.

Moderators read the log on the dashboard at `/admin/event-log`, next to `/admin/audit`. It has filters for server, category, event, member, moderator, channel and date, a text search, before-and-after views for edits, pagination, and an **Export CSV** button that downloads every event matching the current filters.

Posting the log into Discord is off by default. A server admin turns it on with `/eventlog channel:#mod-log` and off with `/eventlog` and no channel.

**Moderator alerts.** Each moderator can choose to get a DM from Sana for the events they care about, such as bans, kicks and timeouts. Every event type can be ticked on its own. They pick them with `/modalerts` in the server (which also has a "Send me a test" button), or under **Alerts sent to you** on the Event Log page. Alerts are off until someone opts in. They only go to people who are still in the server and are still moderators there: they have a moderation permission in Discord (Timeout, Kick or Ban Members, Manage Messages, Manage Server or Administrator) or a moderator role for that server on the website. Nobody is alerted about something they did themselves. Website accounts need a linked Discord account to get alerts. Choices are saved in `sdac.db` (table `mod_alert_subscriptions`).

What the bot needs:

- **Server Members Intent** (Developer Portal > Bot > Privileged Gateway Intents) for joins, leaves, kicks, nickname, role and timeout events. If Discord has not allowed it, Sana logs a clear warning and keeps running without member events instead of crashing.
- **Message Content Intent** for message text in edits and deletions.
- **View Audit Log** to show who made a change. Without it, the actor shows as unknown.
- **Embed Links** in the log channel, if one is set.

Message text is only available for messages Sana has seen since it last started (it keeps the latest 5,000 in memory). Edits and deletions of older messages are still logged, with a note that the original text was not cached. See [DISCORD_PERMISSIONS.md](DISCORD_PERMISSIONS.md) for setup.

### Dashboard Pages

```text
/                              Public submissions
/about                         Public bot landing page and invite flow
/setup-guide                   Public server-owner setup guide
/guessing                       Guessing leaderboard
/achievements                   Monthly achievements
/servers                        Server list
/stats                          Public stats
/account/register               Create a dashboard account
/account/login                  Dashboard account login
/account/forgot-password        Email a password reset link
/account/reset-password         Choose a new password from the emailed link
/account                        Dashboard account profile
/my-submissions                 Signed-in media, quote, event, and meetup history
/admin/login                   Admin login
/admin                         Role-aware Staff Home
/admin/moderator               Moderator workbench
/admin/server-owner            Server Owner workbench
/admin/bot-owner               Bot Owner workbench
/admin/overview                Metrics overview
/admin/quotes                  Quote moderation
/admin/settings
/admin/game-library
/admin/seasons
/admin/onboarding
/admin/maintenance
/admin/install-doctor
/admin/approvals
/admin/owner-portal
/admin/server-health
/admin/media
/admin/jobs
/admin/privacy
/admin/analytics
/admin/monthly-report
/admin/releases
/admin/production-health
/admin/moderation
/admin/guild/GUILD_ID/config.json
/audit
/admin/audit
/admin/event-log               Discord server event log
/admin/event-log.csv           Event log CSV export (uses the page's filters)
/export/audit.csv
/export/monthly-report.csv
/admin/health
/api/stats
/api/servers
/api/leaderboard
/api/server/GUILD_ID
```

### Windows

Download `Sana-Chan-Windows-Installer.exe` from the latest GitHub release, run it, enter the Discord token, then start Sana-Chan with:

```bat
start-sdac.bat
```

After latest official is installed on Windows, update with:

```bat
update-sdac.bat latest-official
```

Windows accepts the same channel and version names:

```bat
update-sdac.bat "Version 3"
update-sdac.bat 3.0
update-sdac.bat "Version 2"
update-sdac.bat latest-experimental
```

The release also includes `Sana-Chan-Windows-Update.ps1` for Windows-only
updates.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Sana-Chan-Windows-Update.ps1 latest-official
```

## Do Not Upload Or Commit

- `.env`
- `sdac.db`, `*.db-wal`, or `*.db-shm`
- `media/`
- `backups/`
- `deploy-backups/`
- `venv/` or `.venv/`
- `__pycache__/`

The local `server/` folder is the clean upload folder for manual Ubuntu updates.

## Sana-Chan app Install

The dashboard also works as an installable web app. Open the dashboard in a modern mobile or desktop browser and use the browser install prompt, or tap the in-page **Install App** button when it appears. This uses the existing website, Discord login, server selector, submissions, games, and admin pages; no app-store install is required.

The app entry point is `/app`. It sends admins to the admin overview, signed-in users to their account, and guests to the public dashboard.

## Official Native App Scaffold

The official Sana-Chan app scaffold lives in `apps/sana-official-app`. It uses Vite and Capacitor so the existing Flask dashboard remains the source of truth while mobile builds use the packaged Sana-Chan shell. The current app display name is `Sana-Chan`, and it defaults to `https://sanachan.bot.nu`.

Recommended path:

- Use Capacitor first for iOS and Android.
- Use Tauri later for desktop builds if a smaller Windows/macOS/Linux app is needed.
- Avoid React Native until SDAC has dedicated JSON APIs for every dashboard workflow.
- Use the Discord Embedded App SDK only for an in-Discord activity, not for a normal app-store app.

The native scaffold reads `GET /api/app/bootstrap` for app metadata, current login/session state, server access, theme/layout settings, useful routes, and release info.

If the app shell runs from another origin during development, set `SANA_APP_ALLOWED_ORIGINS` on the dashboard server, for example `http://localhost:5174,capacitor://localhost`.

Android supports both direct APK/sideload testing and Play Store AAB builds. See `apps/sana-official-app/README.md` for the exact Android SDK, APK, and store build commands.

## Update Scope Labels

Sana-Chan keeps the bot, dashboard, and companion app in one repository while the app depends on the dashboard backend. Every release note should identify the affected product scope:

- `Bot update` for bot/dashboard/server-only changes.
- `App update` for Sana-Chan-only changes.
- `Bot and App update` for changes that affect both the server/dashboard and Sana-Chan.

Use the same scope wording in GitHub release titles, Discord update announcements, and `RELEASE.md` entries so server owners know whether they need to update the server, the Android app, or both.

## Dashboard Performance

The dashboard uses short-lived runtime caching for public stats, admin overview metrics, and Discord OAuth server/member lookups. Media and PWA assets receive browser cache headers, larger text/JSON responses are gzip-compressed when supported, image galleries use thumbnails plus lazy loading, and My Submissions is paginated to avoid large single-page responses.

If the nginx template is installed with `scripts/install_nginx_site.sh`, nginx also enables gzip and sends cache headers for media, the PWA manifest, the service worker, and the app icon.
