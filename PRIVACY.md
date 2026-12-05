# Privacy Policy

_Last updated: 24 October 2026_

OwO Boss Helper is an independent community Discord bot developed by Hassaan.

## Data the bot stores

The bot stores only the information needed to provide its features and operate safely:

- Discord server IDs, server names, owner IDs, approximate member counts, channel counts, installation status, and aggregate command-use counts.
- Server-access restriction records, including a denied server's ID and name, the date of the restriction, the bot-owner account that applied it, and an optional private administrative note.
- Discord user IDs, display names, and Discord account usernames associated with saved team templates and boss-ticket entries.
- When a server manager enables optional ticket nickname markers, the bot stores the member's prior server nickname, the last nickname applied by the bot, and whether that member chose to show or hide the suffix so it can update or restore the name safely.
- The bot stores whether a member has personally paused ticket tracking in a server. Paused members are not added by later ticket checks until they resume tracking.
- Saved team animals, positions, and weapon IDs.
- Opt-in Knowledge-reminder and XP-forecast settings associated with a Discord user ID, including reminder status and interval, mention preference, saved normal/Knowledge weapon presets, switch-back state, recent tracked streak/message state, activity assumptions, tie/loss rates, maximum streak, combined Knowledge quality, Knowledge switching interval, and forecast line count.
- Optional private grinding reports store the user's Discord ID, deduplication identifiers, Pacific day, recorded XP and boss reward totals, and daily DM delivery state. If you click the helper’s 💾 on your OwO team card while tracking is on, numbered pages you view save the latest pet emoji names, levels and visible XP for each team across servers. These snapshots are replaced when you rescan the teams. Tracking is off by default and can be turned off with `/grinding-report`. Progress and delivery records are retained for about 30 days; full response text is not stored.
- Top.gg vote events associated with a Discord user ID, including the vote time, when the next vote becomes available, vote weight, thank-you and reminder delivery state, and the member's global opt-in or opt-out preference.
- Neon weapon scan entries for public NeonUtil inventory pages, including Discord owner ID, weapon ID, quality values, max-possible status, recognized weapon/passive filters, and learned blueprint text.
- Public animal facts learned from official OwO Dex responses, including animal name, rank, aliases, global caught total, economy values, six base stats, description, and public image or emoji metadata. The requesting member's personal zoo count and the source message, channel, server, and user IDs are not stored with these records.
- Trusted guide-expert Discord user IDs and display names, plus published team-guide names, aliases, categories, displayed authors, summaries, optional full-guide text, ratings, composition, creator/editor IDs, and version history metadata.
- Reported boss-ticket counts, update sources, last ticket activity times, and automatic expiration times.
- A confirmed public boss hit can update the same user's existing ticket entries across servers. It does not create new entries or show which other server the hit came from.
- Public OwO guild-boss message IDs and public `owobot.com` battle-log UUIDs used temporarily to deduplicate confirmed Top 10 ticket uses. The helper does not copy or store the full linked battle-log page.
- Recorded boss-hit summaries can store the server ID, fighter's Discord ID, Pacific day, net boss HP removed, and public battle-log UUID for deduplication and leaderboards. Server-wide player standings are shown in that server; global standings show server names and public battle-log links. Turning off ticket tracking stops ticket counts and nicknames; hits already visible on a public OwO boss card still count toward damage standings. When the helper can verify the owner from the original OwO mailbox or Discord metadata, it can process the linked hits without storing the rest of the mail.
- Configured Discord channel or thread IDs and message IDs used for cooldown alerts, daily boss reports, and ticket boards.
- Per-server helper and OwO command-prefix settings.
- Per-server daily totals of confirmed defeated and escaped guild bosses.
- Opt-in boss-notification consent timestamps and member-selected rules, including Discord user/server IDs, reward type, minimum, recurring or one-boss mode, and the boss lifetime associated with a one-boss rule.
- Public guild-boss reward snapshots (weapon shards, both crate amounts, XP, x2 markers, source message IDs, and consistency counters) plus short-lived DM delivery status used to prevent duplicate alerts.
- Operational logs containing events, warnings, and errors.

The bot does not intentionally store ordinary conversation content. It temporarily reads relevant messages to recognize supported OwO commands and responses.

The bot does not request Discord presence data or a complete server-member list. Configured decision-role IDs are used only to authorize HIT/SKIP and sticky controls. New-boss announcements do not ping those roles or individual members.

## Why the data is used

Data is used to generate boss commands, restore saved teams, provide opt-in Knowledge reminders and personal XP forecasts, maintain ticket and cooldown boards, authorize configured boss-decision helpers, send optional fighter-role HIT alerts, deliver member-requested boss reward and end DMs, produce daily boss outcome reports, reconcile public Top 10 boss hits, manage personal Neon weapon dex queues, provide cached public animal information, publish trusted expert team guides, remove inactive ticket entries, optionally display ticket availability in server nicknames, restore managed nicknames, show optional Top.gg vote history, deliver one-time opt-in vote reminders, publish the bot's server count to Top.gg, diagnose problems, measure bot usage, notify the developer when the bot joins or leaves a server, and enforce server-level access restrictions for the hosted bot.

## Storage and sharing

Runtime data is stored on the bot's private hosting server in local SQLite databases, JSON configuration files, and rotating logs. Data is not sold to advertisers or shared for advertising.

## Retention and deletion

- Current ticket-board entries expire after 48 hours without a successful manual ticket check or a confirmed public Top 10 hit. Personal tracking, block, and nickname preferences are preserved so the user's chosen controls continue to work.
- Public battle-log UUID deduplication records and boss-message observations are automatically removed after approximately seven days.
- Boss reward snapshots and notification delivery records are automatically removed after approximately seven days. Recurring rules remain until disabled; one-boss rules are removed when that boss ends or a newer boss supersedes it.
- Members can disable one notification rule or all rules in a server with `/boss-notify` or `H boss notify`. When a member has no notification rules in any server, the stored DM-consent record is removed too.
- Users can clear their scanned Neon weapon entries with `H weapon clear`.
- The bot owner can revoke trusted guide-expert access. Published guide correction or deletion requests can be sent to the developer through the contact method below.
- Cached animal records contain global public game facts rather than a member's personal activity. Corrections can be requested when an official OwO response or source catalog has changed.
- Server managers can remove ticket-board users with `/boss-ticket-remove`.
- Ticket nickname markers are disabled by default. Each member can hide or show their marker, remove their current board entry, pause ticket tracking, or resume it later. Disabling the server feature attempts to restore every nickname managed by the bot and remove the associated restoration state after a successful cleanup.
- Users can delete saved team templates through the documented team commands.
- Members can disable Knowledge reminders at any time. Saved reminder presets and forecast assumptions remain available until the member changes them or requests deletion.
- Members can disable Top.gg vote reminders from the reminder DM, the vote panel, `H vote off`, or the equivalent configured-prefix command. Ignoring a vote reminder produces no repeat DM for that vote. Vote history remains available for the member's count until deletion is requested.
- Server metadata may remain as historical installation statistics after the bot leaves a server.
- Server-access restriction records remain until the developer removes the restriction. Removing the bot from a server does not automatically remove that server from the denylist.
- The developer can remove stored records when requested and reasonably verifiable.

## Security

The Discord bot token and runtime databases are not committed to the public source repository. Hosting access is restricted and backups should be protected.

## Contact

Questions and deletion requests can be opened through the project's GitHub issue tracker:

https://github.com/thehoho/owo-boss-helper-discord-bot/issues/new

Users should not post sensitive information publicly. The developer will arrange private verification when needed before deleting user-associated records.
