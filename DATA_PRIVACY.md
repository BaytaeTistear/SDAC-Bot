# Data Privacy Operations

Signed-in users can download a JSON export or request deletion from `/account/privacy`. Deletion requests require administrative verification to prevent impersonation and accidental destructive action.

Retention settings cover audit entries, the Discord server event log, rate-limit records, pending submissions, and local originals.

The server event log stores the text of edited and deleted messages, member names and IDs, and moderator actions with their reasons. It is visible only to dashboard moderators for servers they can manage, and is deleted after `audit_retention_days`. Tell your members the server keeps this log, and shorten the retention if your community needs it. Operators should document jurisdiction-specific retention requirements, process verified deletion requests promptly, and preserve only narrowly required security/audit records.

Never place passwords, Discord bot tokens, SMTP credentials, webhook secrets, or OAuth secrets in support tickets, exports, logs, or screenshots.
