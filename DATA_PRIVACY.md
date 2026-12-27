# Data Privacy Operations

Signed-in users can download a JSON export or request deletion from `/account/privacy`. Deletion requests require administrative verification to prevent impersonation and accidental destructive action.

Retention settings cover audit entries, the Discord server event log, rate-limit records, pending submissions, and local originals.

The server event log stores the text of edited and deleted messages, member names and IDs, and moderator actions with their reasons. It is visible only to dashboard moderators for servers they can manage, and is deleted after `audit_retention_days`. Tell your members the server keeps this log, and shorten the retention if your community needs it. Operators should document jurisdiction-specific retention requirements, process verified deletion requests promptly, and preserve only narrowly required security/audit records.

Sana's optional plugins store what they need, only on servers that turn them on: birthdays members enter, who invited whom, tickets (and their transcripts, posted in the Discord channel the server chose), giveaway entries, poll votes, coins and items, paid plan end dates, and wallet addresses members connect. Members can remove their own birthday with `/birthday forget` and their wallet with "Forget my wallet". Sana never receives payment details or wallet keys.

Never place passwords, Discord bot tokens, SMTP credentials, webhook secrets, or OAuth secrets in support tickets, exports, logs, or screenshots.
