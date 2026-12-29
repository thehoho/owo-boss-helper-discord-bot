# v0.16.34-beta — Inspect a locked boss

Use `owo boss i` or the configured prefix to inspect all three pages during a lock. Exact status requests such as `owo boss` and `wboss` (when the prefix is `w`) are blocked where Discord AutoMod is available. Ticket checks, inspection cards and normal chat remain available.

The configured boss channel gets one unpinned lock notice. It shows the unlock time and a copyable Neon command with the existing inline current/max HP pairs. Without a verified blueprint it explains how to generate one. Fresh data edits the message; repositioning requires 12 human messages and two minutes. Unlock, outcome, expiry and replacement retire it.

## Operations

- No new permissions, settings or database migration. Existing administrator and boss decision role checks still apply.
- Startup rechecks saved rules, replacing the old inspection-blocking pattern only after confirming removal of the helper's own rule. Missing Manage Server access or full slots are reported. Never free slots by changing staff rules.
- Status cleanup rechecks the OwO author and encounter before deletion. Discord-exempt users can still post status commands. Removal cannot prevent every fight.
- For live validation use an authorized non-exempt member: check private status rejection, successful inspection, updated sticky and cleanup after unlock. Do not use a ticket.
- Rollback target: v0.16.33-beta (e3898a2). Ensure active locks are released before downgrading; that version can block inspection.
