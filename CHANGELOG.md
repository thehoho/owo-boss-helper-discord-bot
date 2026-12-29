## v0.16.36-beta - Boss lock command boundaries

- Block bare boss status requests and unknown arguments during locks, including `owoboss b` and multi-word requests. Only a complete first token of `i`, `t`, `ticket` or `tickets` selects a safe response, even with trailing arguments.
- Share the matcher with the inspection and ticket readers. Keep one helper-owned AutoMod rule, existing sticky and expiry, and verified-card cleanup.

## v0.16.35-beta - Boss status argument hotfix

- Block the reported `owoboss a` display form during locks, including configured-prefix equivalents. Inspection and ticket commands remain available. Existing locks refresh the helper-owned rule on recovery without resetting the sticky or expiry.

## v0.16.34-beta - Inspection during boss locks

- Keep inspection and its three-page blueprint reader available. Only exact status commands are blocked and only verified current status cards are removed.
- Maintain a single unpinned blueprint in the configured boss channel with relative expiry and live HP. Recover missing notices and retire old helper rules safely.

## v0.16.33-beta - Defeat counts and all-time hitters

- Keep confirmed wins when a pre-defeat status card is edited later. Attribute results to their Pacific event date, including encounters spanning reset.
- Add a paginated server ranking by each player's best single ticket. Show server, player and battle link on the global all-time board, keeping resolved player names independently of log availability.

## Hosted moderation rollout

- Enable manual boss locks and optional Discord AutoMod across servers. Require a live boss status, not an inventory scan. Post one concise lock notice with the current Neon command when available.

## v0.16.31-beta - Boss responsiveness, temporary locks and HP pairs

- Move HP recognition and serialized atomic config writes off the event loop, reuse recognition by image content, and reduce duplicate prefix reads and status polls.
- Add test-only administrator/decision-role `h boss lock` and `h boss unlock`, bounded reconciliation and optional exact-command AutoMod. Moderation is disabled by default. A timer alone cannot count a moderated boss as escaped.
- Put three remaining/max HP pairs directly in the Neon command. Keep original maxima through battle-log refreshes; ask for a retry if HP cannot be verified.
- [Release notes and verification](docs/release-notes/RELEASE_NOTES_v0.16.31-beta.md).

## v0.16.30-beta - Boss card damage fallback

- When an OwO battle log is unavailable, the leaderboard can count the damage from a defeated boss card if the fighter's row has exactly one linked ticket.

## v0.16.29-beta - Boss leaderboard and team XP fixes

- Public boss-card hits count even when ticket tracking is off. Ticket counts and nickname preferences are unchanged.
- Leaderboard controls keep working after a bot restart or a long pause.
- Team XP tools keep each pet paired with its own XP and level when OwO edits the card.

## v0.16.28-beta - Automatic team capture for grinding reports

- Grinding reports scan and save numbered OwO team pages after the helper’s 💾 reaction. The helper panel follows the original card, and the next daily DM includes a one-time setup tip.

## v0.16.27-beta - Per-pet battle XP and leaderboard updates

- Grinding reports credit battle XP per active pet. Saving both XP rosters in Team XP Tools also counts secondary pets at half base XP.
- Single-ticket leaderboards show the global top 20 on one page. The local leaderboard lets players browse all recorded hitters, 20 per page, with separate numeric cells.
- Added `h top` as a shortcut for `h leaderboard`.

## v0.16.26-beta - Leaderboard pagination and layout

- Boss leaderboards show up to 20 results with previous/next navigation and a page counter. Damage and ticket counts are aligned while scroll links stay clickable.

## v0.16.25-beta - Cross-server boss-ticket updates

- A newly observed Top 10 battle log updates the player's existing tracked ticket counts across servers, even if the source server has no ticket entry for that player.
- Duplicate logs do not deduct again. Untracked, paused, blocked, and expired entries are not added or revived.

## v0.16.24-beta - Leaderboard Menu and Grinding Reports

- Added `h leaderboard` and `h boss leaderboard`, with five selectable rankings, a day toggle, and scroll icons for battle logs.
- Daily guild reports highlight the top hit. Verified OwO boss mail can record hits for another installed guild when its name matches uniquely.
- Added private opt-in grinding reports for battle XP, normal hunt pet XP, and boss mail rewards. Each pet gets the full XP shown on its line and is grouped by its OwO emoji name.

## v0.16.23-beta - Boss Leaderboards and Knowledge Timing

- Rewrote the Neon weapon dex guide as copyable plain text, based on Pencilvester's notes.
- Added daily guild boss standings and recorded one-ticket damage to `/boss-leaderboard`. The command defaults to the last completed Pacific day; `today:True` shows the current day.
- Added global placement and the highest recorded one-ticket hit to daily boss reports. Local player totals and the global single-ticket record use unique readable battle logs, not the damage total printed in OwO Mail.
- Knowledge prompts now require an OwO reply match or an exact battle-author match and skip obsolete switch prompts when another battle has already started.

## v0.16.22-beta - Compact Top.gg Vote Messages

- Shortened the vote thank-you DM to the total votes, total points, and next-vote time.
- Shortened the next-vote reminder to one line while keeping the vote and opt-out buttons.
- Renamed the thank-you link to the clearer **Vote on Top.gg** label.
- Updated the public version to 0.16.22-beta; vote tracking and reminder behavior are unchanged.

## v0.16.21-beta - Top.gg Pagination and Secret Safeguards

- Fixed Top.gg v1 vote pagination to stop on the documented empty result page instead of repeatedly following its final cursor.
- Added repeated-cursor protection and shared HTTP 429 backoff so a malformed page or rate limit cannot create a request storm.
- Preserved pending thank-you delivery during API backoff, allowing an already imported active vote to be acknowledged without another Top.gg request.
- Added repository-wide secret rules, broader ignored credential formats, a staged/tracked secret scanner, and automatic pre-commit/pre-push hooks.
- Added regression coverage for the real empty-page cursor behavior and repeated-cursor safety stop.
- Updated the public version to 0.16.21-beta; no new dependency, slash command, Discord permission, or inbound network port is required.

## v0.16.20-beta - Complete Top.gg Vote Acknowledgements

- Added an immediate thank-you DM for every newly imported active Top.gg vote, including that vote's weight, the member's cumulative vote count and points, and the exact next-vote time.
- Reduced authenticated vote synchronization from five minutes to one minute so new votes are acknowledged promptly without exposing an inbound webhook endpoint.
- Added persistent per-vote acknowledgement state, including a safe automatic migration for the existing vote database and one-attempt handling when a member has DMs closed.
- Prevented old expired votes from producing surprise DMs during the first production backfill while retaining them in each member's history.
- Expanded regression coverage for database migration, active-vote filtering, cumulative totals, weighted votes, next-vote timestamps, and duplicate-DM prevention.
- Updated the public version to 0.16.20-beta; no new dependency, slash command, Discord permission, or inbound network port is required.

## v0.16.19-beta - Optional Top.gg Voting and Reminders

- Added `H vote`, compact `HV`, configured-prefix equivalents, and `/vote` with a direct Top.gg link and per-member recorded vote totals.
- Kept voting fully optional: no existing or future-facing bot capability is gated by this release.
- Added a global opt-in 12-hour reminder that sends one DM when the latest vote expires, never repeats after being ignored, and includes a one-click unsubscribe control in every notification.
- Added deduplicated SQLite vote history plus authenticated Top.gg API polling, avoiding a new public webhook service or inbound firewall port.
- Added periodic server-count publishing to Top.gg when `TOPGG_TOKEN` is configured.
- Added `topgg_votes.db` to protected backups and documented the new stored data and deletion controls.
- Added regression coverage for alias parsing, vote deduplication, weighted counts, API overlap, reminder scheduling, opt-out clarity, and slash-command registration.
- Updated the public version to 0.16.19-beta; startup creates one SQLite database and registers one slash command, with no new Python dependency or Discord permission.

## v0.16.18-beta - Saved Knowledge Plans and Category-First Guides

- Persisted each member's Knowledge switching interval as part of the existing global XP forecast model: always equipped or every 10, 50, 100, 500, or 1,000 battles.
- Applied that saved interval to the compact Team XP **Your model** estimate and to the full level forecaster after restarts and across servers.
- Raised combined Knowledge quality support from 15% to 30% for weapons carrying two fabled Knowledge passives.
- Removed the redundant forecast stats control and **Model + Max Knowledge** line, named the three pets directly in the progress header, and increased visible forecast rows to 20 per page.
- Removed two unnecessary next-level simulations from every full-forecast refresh and two more from each compact Team XP render.
- Changed plain guide browsing into a category-first flow: choose a category, then choose a team; direct searches still work without the browser.
- Prioritized the general **Boss**, **Streak**, and **Breaker** categories and clarified that one team may use several categories while weapon names belong in searchable aliases.
- Added an automatic SQLite migration for the saved Knowledge interval and expanded XP/guide regression coverage.
- Updated the public version to 0.16.18-beta; no dependency or Discord permission change is required.

## v0.16.15-beta - Global Knowledge Reminder Profiles

- Made each member's Knowledge-reminder status, interval, mention preference, normal preset, Knowledge preset, streak state, and switch-back state global across every mutual server.
- Added an automatic migration from server-scoped profiles to one profile per member, keeping the newest settings and the newest available weapon presets.
- Updated reminder guidance to clearly state that enabling, disabling, or changing presets applies everywhere.
- Added regression coverage for cross-server preset use, cross-server reminder delivery, global updates, restart persistence, and legacy database migration.
- Updated the public version to 0.16.15-beta; the database migration runs automatically and requires no slash-command, dependency, or Discord permission change.

## v0.16.14-beta - OwO Fight Reminder Compatibility

- Added OwO's `fight` battle alias to Knowledge-reminder command recognition, including compact forms such as `owofight` and configured-prefix forms such as `wfight`.
- Fixed enabled reminder profiles failing to associate an OwO battle result with the member when that member used `owo fight` instead of `owo b` or `owo battle`.
- Added regression coverage for spaced, compact, long, short, and configured-prefix battle commands.
- Updated the public version to 0.16.14-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.13-beta - Knowledge Reminder State Consistency

- Fixed normal- and Knowledge-weapon saves silently disabling an already enabled reminder profile.
- Kept Enable and Disable as the single authoritative reminder choice across `H reminders`, `/xp-reminders`, and the Team XP bell.
- Made preset changes cancel only an unfinished switch-back step, preventing stale restore commands without turning future reminders off.
- Added clear save confirmations that report whether reminder tracking remains enabled or disabled.
- Added success logging for Knowledge and normal-weapon prompts so future milestone reports can be verified from production logs.
- Added a regression covering enable → save normal → save Knowledge → streak-9 win → streak-10 switch prompt.
- Updated the public version to 0.16.13-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.12-beta - Knowledge Emoji Consistency

- Replaced the generic brain in the Knowledge setup title with the bot's registered Knowledge passive emoji.
- Replaced the generic brain references in the setup instructions and reminder panel with the same Knowledge emoji used by the Team XP button.
- Preserved the brain as a safe fallback only when the application emoji registry is unavailable.
- Updated the public version to 0.16.12-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.11-beta - Optional Knowledge Presets

- Allowed members to enable Knowledge-switch reminders without saving normal or Knowledge weapon IDs.
- Added simple milestone prompts that say when to switch to Knowledge and when to switch back to normal weapons.
- Preserved the existing copyable weapon commands automatically whenever compatible normal and Knowledge presets are available.
- Kept ties from closing the Knowledge step in both simple-prompt and saved-command modes.
- Replaced the direct Knowledge-ID form with a clear two-method setup guide.
- Added **Enter IDs** for manual six-character weapon entry and **Save equipped** for reading Knowledge weapons from a fresh OwO team page.
- Updated the reminder panel to show whether it is using simple prompts or copyable commands.
- Updated the public version to 0.16.11-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.10-beta - XP Scope and Current TapDeck Card

- Replaced the long `H XP` exclusion list with the direct rule that its multiplier applies only to battle XP on the primary team.
- Updated the TapDeck Lite card for 40 saved command keys, appearance customization, global or per-key delays and cooldowns, guarded slash-command sending, and optional 24-hour clipboard history.
- Updated the privacy copy to reflect Google Play's no-data-collected-or-shared declaration and the app's offline, permission-free local-storage design.
- Made Google Play the only installation link and removed the GitHub APK, release-note, source, and privacy buttons from the public card.
- Removed the runtime GitHub release lookup, making `H Grind`, `H TapDeck`, and `/tapdeck` immediate and independent of GitHub API availability.
- Updated the public version to 0.16.10-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.9-beta - Clearer H XP Guide

- Rewrote `H XP` in concise B2-level English without changing any XP formulas or totals.
- Removed the unnecessary sentence about the chance of losing a battle.
- Replaced the dense milestone paragraph with a compact monospaced 1K/10K comparison table.
- Labeled the table as direct extra XP for one Knowledge-equipped pet and explained that parentheses contain switch counts.
- Replaced the redundant calculation explanation with a direct description of what the table shows.
- Simplified the guide credit while preserving Heather's named, linked attribution.
- Updated the public version to 0.16.9-beta; no database migration, slash-command schema, dependency, or permission change is required.

## v0.16.8-beta - Extended Knowledge-Switch Simulations

- Expanded `H XP` from a single 1,000-win comparison to side-by-side 1,000- and 10,000-streak totals.
- Labeled every comparison as extra XP per pet and included the number of weapon-switch battles through 10,000.
- Calculated the 10,000 results milestone by milestone using the documented square-root formulas instead of scaling the 1,000 result.
- Added a `/xp-calc` maximum-streak option, defaulting to 10,000, for custom 10/50/100/500/1,000 switching horizons.
- Kept current streak responsible for the calculator's average battle XP and maximum streak responsible for its switching comparison.
- Clarified that `/xp-calc` holds the highest teammate level fixed, while Team XP's full forecaster levels all three pets together.
- Updated the public version to 0.16.8-beta; no database migration, dependency, or permission change is required.

## v0.16.7-beta - Persistent XP Model and Guide Attribution

- Persisted each member's forecast settings after submitting the XP calculator form, including activity, tie/loss rates, maximum streak, Knowledge quality, and line count.
- Loaded the saved model across restarts and servers, and applied it automatically when the member next opens Team XP or its full forecaster.
- Kept the unchanged normal estimate beside a distinct modeled estimate and modeled maximum-Knowledge estimate for transparent comparison.
- Added visible attribution to Heather's original Pet EXP guide at `owo.bwep.net/exp/` in `H XP` and Team XP tools without adding it to the calculator form.
- Added an automatic SQLite table migration and regression coverage for persistence, loading, modeling, and attribution.
- Updated the public version to 0.16.7-beta; no dependency, slash-command schema, or permission change is required.

## v0.16.6-beta - Compact Team XP Controls

- Kept XP Calculator labeled and changed the four supporting Team XP actions to icon-only buttons.
- Placed all five Team XP controls on one compact row.
- Preserved one-click normal-preset capture from the currently displayed OwO team.
- Displayed each current normal weapon ID in the Knowledge form before accepting replacement Knowledge IDs.
- Kept reminders private and changed the save icon's private help to explain the direct team-import command.
- Updated reminder setup copy to identify the new icon-only normal and Knowledge controls.
- Added regression coverage for button layout, icon identity, current-ID visibility, and one-click normal saving.
- Updated the public version to 0.16.6-beta; no database migration, dependency, slash-command schema, or permission change is required.

## v0.16.5-beta - Forecast Layout Refinements

- Replaced text/symbol level markers with Discord's native `🆙` and `⬛` emojis.
- Added vertical separators between the three pet level columns and the forecast metrics.
- Made all forecast Settings inputs optional while retaining their displayed current values.
- Gave Maximum streak and Knowledge quality their own independent fields.
- Restored adjustable forecast line count with a 20-line default.
- Added focused regression coverage for native markers, column separation, optional fields, independent values, and pagination defaults.
- Updated the public version to 0.16.5-beta; no database migration, dependency, slash-command schema, or permission change is required.

## v0.16.4-beta - Compact XP Forecasting

- Rebuilt the full-team forecast as a compact level-event table without progress percentages.
- Added optional Stats and Streak controls while preserving cached pagination and all six Knowledge scenarios.
- Consolidated activity and Knowledge inputs into one Settings form and removed the separate Knowledge/line-count modal.
- Added configurable loss-rate modeling: losses award loss XP, reset the projected streak, and affect future milestone timing.
- Reset activity defaults to zero so forecasts never silently assume a member's daily grinding values.
- Added clear placeholders for huntbot/boss fixed XP and baseline/Patreon hunt XP, plus a Neon Global hint for tie/loss estimates.
- Explained Knowledge per pet as an additive multiplier and its effective percentage increase.
- Updated the public version to 0.16.4-beta; no database migration, dependency, slash-command schema, or permission change is required.

## v0.16.3-beta - Interactive Team XP Forecasting

- Combined the next-level forecast into the main Team XP tools response and removed the redundant forecast button.
- Stopped mentioning the reacting member and stopped auto-deleting the Team XP tools response.
- Matched the supplied forecast scale by modeling 2,000 battles/day, 200,000 fixed XP/day, 21 XP/hunt, 0.82% ties, and a 2,600 maximum streak as editable defaults.
- Added a paginated full-team level progression forecast with adjustable activity, Knowledge quality, and up to 99 level-event lines.
- Added a no-icon scenario control cycling Always equipped and every 10/50/100/500/1,000 milestone plans, with normal-versus-selected battle savings.
- Changed Save Knowledge to accept one to three six-character weapon IDs directly while retaining unchanged normal weapon positions.
- Cached generated forecast pages and deferred heavier recalculations so pagination is immediate and Discord interactions are acknowledged on time.
- Added regression coverage for the reported team, six plans, persistent no-ping replies, direct Knowledge IDs, and Discord field-size limits.
- Updated the public version to 0.16.3-beta; no database migration, dependency, slash-command schema, or permission change is required.

## v0.16.2-beta - OwO Footer Streak Parsing

- Read visible embed-footer text from both raw Discord payloads and discord.py message objects.
- Fixed team forecasts falling back to streak 0 and 200 XP/battle when OwO placed `Current Streak` in the footer.
- Verified the reported streak-1,734 layout now produces 369.5 XP/battle.
- Simplified the private team buttons to Stats, Abacus, sword, Knowledge, bell, and the existing save-team icon.
- Added exact raw-footer and button-icon regression coverage.
- Updated the public version to 0.16.2-beta; no database migration, slash-command change, dependency, or permission change is required.

## v0.16.1-beta - Streak-aware XP Forecasts

- Replaced manual average-XP entry with an XP-per-battle estimate calculated from the current streak.
- Corrected next-level forecasts to use the current-streak model, dynamic catch-up at every level, and optional fixed daily XP outside battle multipliers.
- Reorganized team forecasts into three inline pet cards with level, XP remaining, multiplier, normal battles, and Knowledge battles.
- Reused application-owned animal, calculator, weapon, reminder, and Knowledge emojis in the team XP panel and buttons, retaining Unicode fallbacks.
- Updated `/xp-calc` to require the member's current streak and accept optional fixed XP per day; the team reaction reads streak automatically.
- Added regression coverage for the supplied streak-1,265 example: 358.3 XP/battle, 4,128 battle-only rounds, or 3,741 with 200,000 fixed XP/day across 2,000 battles.
- Updated the public version to 0.16.1-beta; the slash-command schema changes, with no database migration, permission, or dependency change.

## v0.16.0-beta - XP Switching and Reliability

- Added a concise, prefix-aware Pet XP guide through `H XP`, `H EXP`, and their compact forms.
- Added `/xp-calc` with level-range XP, dynamic per-level catch-up, configurable average XP and battles per day, optional Knowledge quality, and 10/50/100/500/1,000 milestone comparisons.
- Expanded the existing OwO-team helper reaction into a private team-aware panel with next-level forecasts, an interactive calculator, normal/Knowledge preset capture, reminder settings, and the existing team-template guidance.
- Added opt-in Knowledge-switch reminders through `H reminders` / `Hreminders` and `/xp-reminders`; only the member's paired battle command/result is tracked.
- Prompted before selected milestones, retained the Knowledge preset through ties, restored normal weapons after wins or losses, and alternated `ww` / `wuse` for multi-weapon packets.
- Persisted settings, presets, deduplication, and pending restore state in the new auto-created `xp_reminders.db`; added it to online backups and migration documentation.
- Credited the public OwO Pet XP reference, community data sheets, and Heather/Hasse without extrapolating the supplied streak model above 122,500.
- Removed the redundant message GET used only to react to rapid Neon edits, the largest observed source of Discord rate-limit pressure.
- Contained reply/send permission failures, fixed `/boss-notify` paths with no confirmation view, and deferred heavier saved-team interactions before database work.
- Changed both guild-boss safety polls from one minute to five minutes; complete gateway edits still update immediately.
- Updated the public version to 0.16.0-beta; startup creates one SQLite database and registers two slash commands, with no new Discord permission or dependency.

## v0.15.10-beta - Guide and Discord Request Reliability

- Fixed the Full Guide button for one-page guides by omitting the optional view instead of passing `None` into Discord interaction handling.
- Preserved private pagination for multi-page full guides.
- Used complete gateway boss-card edits directly instead of refetching the same Discord message.
- Coalesced duplicate REST fetches for identical edit versions while ensuring a newer edit version always receives fresh data.
- Changed active-boss safety polling from 15 seconds to 60 seconds and spread restored watchers over startup; gateway-driven updates remain immediate.
- Kept the independent one-minute exact-HP reconciliation fallback.
- Updated the public version to 0.15.10-beta; no database migration, slash-command change, new permission, or dependency change is required.

## v0.15.9-beta - Reliable Team Steps and Ticket Tracking

- Recognized OwO's compact `Successfully changed the team!` response for guided team deletions and additions.
- Accepted standard `w` and `owo` boss-ticket command aliases independently of a server's configured custom OwO prefix.
- Preserved the existing automatic nickname-control reaction after a successfully paired OwO ticket response.
- Applied a tracked member's first newly observed Top 10 battle-log UUID instead of discarding it as a baseline, with durable UUID deduplication.
- Clarified the guide tutorial's usual one-passive composition syntax, retained advanced multi-passive support, and removed internal capacity details from public help.
- Raised the internal guide-only special-animal allowance to 300.
- Updated the public version to 0.15.9-beta; no database migration, slash-command change, or new Discord permission is required.
## v0.15.8-beta - Durable Guide Authoring and On-Demand Special Animals

- Added a complete guide-author tutorial through `H guide help`, `H help guide`, and `/team-guide-help` for composition syntax, Markdown, emoji variables, special animals, previews, and publishing.
- Added auto-saved SQLite guide drafts that resume through `/team-guide-create` after refreshes, timeouts, bot restarts, accidental closes, and validation failures.
- Added explicit **Save draft**, **Close**, and **Discard draft** controls; only publish success or explicit discard clears a saved draft.
- Preserved drafts on duplicate aliases and now identifies the existing guide so an expert can edit it or choose a unique alias.
- Resolved guide animals through exact names and aliases already stored by Animal Dex.
- Prepared official OwO Dex artwork on demand only for special animals actually referenced by a draft, with no bulk animal import.
- Capped guide-only special-animal imports at 250 and reserved 500 of Discord's 2,000 application-emoji slots for other bot assets.
- Updated the public version to 0.15.8-beta; startup creates the `team_guide_drafts` table, adds one slash command, and requires no new Discord permission.
## v0.15.7-beta - Reliable Ticket Resets and Collaborative Neon Dexing

- Fixed the Pacific-midnight race where a database read could refill ticket rows before the reset worker, leaving opted-in Discord nicknames on yesterday's ticket count.
- Synchronized every nickname-enabled guild directly after reset and before ticket-board fan-out; one guild failure is isolated and logged without blocking the rest.
- Allowed any helper in the channel to send the exact `ww` / `wuse` command currently displayed by an active Neon dex session.
- Advanced every matching channel session after OwO and Neon confirm the expected weapon, while keeping unrelated channels and weapon IDs isolated.
- Let valid Neon confirmations advance already-saved weapons instead of leaving the session stuck on an item dexed by another helper.
- Updated the public version to 0.15.7-beta; no database migration, new Discord permission, or slash-command change is required.

## v0.15.6-beta - Existing Bot Emojis in Sticky Notes

- Replaced v0.15.5's automatic external-emoji importer with the existing guide emoji-variable system, so `H sticky` never consumes new application-emoji slots.
- Added sticky-note support for the bot's complete existing weapon, passive, effect, animal, rank, and stat variables, such as `{sword}`, `{crit}`, and `{taunt}`.
- Kept Unicode, Markdown, ordinary text, and direct custom-emoji markup unchanged; Discord's normal access rules still apply to direct external emoji markup.
- Preserved unknown brace variables as text and reported them in the save confirmation so helpers can correct typos without losing the sticky.
- Added `/guide-emojis` instructions to `H help` as the searchable reference for every supported icon name and alias.
- Updated the public version to 0.15.6-beta; no database migration, emoji upload, slash-command change, or additional Discord permission is required.

## v0.15.5-beta - Portable Emoji Stickies

- Made `H sticky` preserve custom emojis from servers the bot cannot access by importing one deduplicated application-owned copy per source emoji ID.
- Kept usable emojis from the current server unchanged and continued to preserve Unicode emojis and ordinary text exactly.
- Added safe limits of 20 unique external emojis per note, 500 cached sticky emojis, and 50 reserved application-emoji slots for core bot assets.
- Made sticky updates atomic from the user's perspective: if any required emoji cannot be downloaded or imported, the existing sticky remains unchanged and the helper explains the failure.
- Documented the portable emoji behavior in `H help`.
- Updated the public version to 0.15.5-beta; no database migration or additional Discord guild permission is required.

## v0.15.4-beta - Compact Boss Notifications and Google Play

- Added the compact `<prefix>boss notify` form alongside the existing `<prefix> boss notify` form, including custom server prefixes and arguments.
- Documented both notification forms in the notification guide and main `H help` card.
- Added the TapDeck Lite Google Play listing as the primary button and title link in `H Grind`, `H TapDeck`, and `/tapdeck`.
- Kept the latest GitHub APK, release notes, public source, and privacy links available as transparent fallbacks.
- Updated installation wording for Google Play while retaining the sideload warning only for the optional GitHub APK.
- Updated the public version to 0.15.4-beta; no database migration or additional Discord permission is required.

## v0.15.3-beta - Complete Effect Catalog and Guide Browser Interaction Fix

- Added the 10 missing current battle effects: Exposed, Frostbite, Heavy Arrow, Pest, Sacred Ward, Sin, Spellskin, Stoneskin, Tether, and Virtue.
- Expanded guide variables, `/guide-emojis`, and owner replacement browsing to all 22 battle effects with stable `EF_` names and familiar aliases.
- Fixed `H guide` category selections losing their parent view during component rebuilding and producing “application did not respond” errors.
- Deferred both category refreshes and private guide opens before database/rendering work so Discord receives an acknowledgement within its interaction deadline.
- Added regression coverage that clicks both dropdowns through the real view lifecycle.
- Updated the public version to 0.15.3-beta; no database migration or additional Discord permission is required.

## v0.15.2-beta - Cross-channel Boss Guidance, Effect Icons, and Guide Categories

- Mirrored the active configured HIT, SKIP, or custom boss decision once after generated commands on official active boss cards outside the configured boss channel.
- Kept the configured-channel sticky lifecycle unchanged and deduplicated each mirror per source boss card, including across HP refresh edits and restarts.
- Added 12 official OwO battle-effect icons as application emojis with stable `EF_` names, aliases, enlarged reference previews, replacement support, and guide variables.
- Added live category dropdowns to `H guide` and `/team-guide`; categories come from saved guide metadata and selected guide details open privately.
- Added regression coverage for mirror gating/deduplication, effect assets and aliases, and normalized guide category browsing.
- Updated the public version to 0.15.2-beta; no database migration or additional Discord permission is required.

## v0.15.1-beta - Notification Guide and Reward-specific x2 Rules

- Added a complete, prefix-aware `H boss notify` guide and linked it from the main `H help` command.
- Standardized public text shortcuts on `WS`, `WC`, `BWC`, and `XP`; removed the old `crate` and `bcrate` shorthand.
- Added reward-specific x2 rules through `WS X2`, `WC X2`, `BWC X2`, and `XP X2`, while plain `X2` continues to match any doubled reward.
- Added matching slash-command choices for every specific x2 reward and clearer shortcut labels for normal minimum rules.
- Preserved explicit DM consent, recurring and one-boss modes, per-boss delivery deduplication, and authoritative defeat/escape handling.
- Updated the public version to 0.15.1-beta; no database migration or permission change is required.

## v0.15.0-beta - Opt-in Boss Reward and End DMs

- Added private, member-controlled reward rules for minimum weapon shards, weapon crates, boss weapon crates, and XP.
- Added any-x2 alerts plus defeated-or-escaped end alerts.
- Added recurring rules and one-boss rules scoped to the current boss, or the next boss when none is active.
- Required explicit consent and a successful test DM before the first rule is stored.
- Combined multiple matching rules into one reward DM per member per boss and deduplicated end DMs.
- Added a strict local reader for OwO's fixed 620×60 reward card, trusted Discord-CDN media only, bounded downloads, three-observation consistency telemetry, and fail-closed behavior.
- Reused the authoritative active-boss and outcome lifecycle so mailbox messages and stale cards cannot trigger notifications.
- Added `boss_notifications.db` to backups; snapshots and delivery state are pruned after seven days.
- Updated the public version to 0.15.0-beta; the SQLite schema is created automatically and no new Discord permission is required.

## v0.14.15-beta - Live Exact-HP Refresh

- Read public battle-log UUIDs from every nested Components V2 URL field instead of rendered text only.
- Read complete chunked JSON responses from OwO's fallback log host under the existing size limit.
- Update the saved command as soon as a newer fight log appears on the latest active boss card.
- Keep older command replies intact while preventing stale cards from being rewritten.
- Added a bounded one-minute reconciliation fallback for missed Discord message-edit events.
- Cache already-read immutable logs and persist the newest applied log timestamp so unchanged cards are no-ops.
- Updated the public version to 0.14.15-beta; no database migration or additional Discord permission is required.

## v0.14.14-beta - Exact Boss HP from Battle Logs

- Persisted the latest generated Neon boss command and bound it to one active boss lifetime.
- Replied once beneath each official active OwO boss status card and edited that reply when fresher fight data appeared.
- Decoded OwO's compressed v2 public battle logs locally and read final HP by authoritative enemy-team ID/order.
- Selected freshness by OwO's battle timestamp, preventing older status copies from rolling HP backward.
- Kept OCR and the 100,000 fallback when no valid log exists; malformed, oversized, stale, and non-three-enemy logs fail closed.
- Added bounded concurrency, timeouts, immutable-log caching, persisted reply deduplication, and restart-safe state.
- Updated the public version to 0.14.14-beta; no database migration or additional Discord permission is required.

## v0.14.13-beta - Complete Emoji Picker and Animal Dex Artwork

- Animal cleanup: unified verified ranked aliases onto one owner target and existing Dex artwork, preserving manual replacements and keeping hidden squid distinct. Added backup-first deletion of only superseded animal `_v3` IDs; sole icons and non-animal assets are protected.
- Hotfix: corrected passive labels to `PS_`, renamed active passive emojis in place, and retained `BS_` guide aliases for compatibility.
- Follow-up: added an explicit Browse all pages autocomplete choice, visible icon ranges, and page-number navigation. Restricted replacement/reference browsing and future Dex imports to gameplay animals plus selected guide specials; retained previous extras only for historical rendering.
- Fixed incomplete-looking replacement discovery by adding a categorized, paginated owner picker directly to `/emoji-replace`; blank arguments now open the picker.
- Added category-filtered autocomplete, normalized PS/W/ST/AN/R/UI labels and compatible guide variables, plus replacement status.
- Renamed active application emojis in place while preserving their IDs and manually uploaded artwork.
- Added background import of official saved Animal Dex emoji sources, including custom animals, with stable dynamic guide keys.
- Persisted original Dex artwork in the existing backed-up `emoji_overrides.db`; manual overrides remain authoritative.
- Added owner-only `/emoji-dex-sync` status, refresh, and a downloadable missing/failed-source report.
- Retained packaged art when no valid Dex source exists; no boss tracking or HP-reading behavior changed.

## v0.14.12-beta - Emoji Reference and Owner Artwork Tools

- Added a public, private-response `/guide-emojis` browser with category filters, search, pagination, aliases, exact guide syntax, and enlarged previews.
- Added owner-only `/emoji-replace` and `/emoji-reset` with preview, confirmation, cancellation, and stale-preview protection.
- Persisted replacement artwork and mappings in `emoji_overrides.db`, included in the standard SQLite backup.
- Kept old application emojis for historical messages; failed uploads and failed database writes preserve the current mapping.
- Added strict source/decoded-image limits, Discord-CDN-only custom emoji downloads, and explicit rejection instead of silently flattening oversized animations.
- Published revision-three game artwork using the full 128px canvas; retained existing IDs and temporary revision-two fallbacks during startup.
- Added unambiguous `{logical_key}` guide variables for every registered icon, while preserving existing aliases.
- No boss tracking, reward alerts, or HP-reading behavior changed.

## v0.14.11-beta - Empty Teams and Compact Guide Composition

- Added a user-owned **Yes, create empty team** / **Cancel** confirmation when `HT C <name>` is not a reply to an official OwO team message.
- Created confirmed empty templates with immediate position-edit controls so members can add any animals and weapons they want.
- Prevented empty creation from silently replacing an existing same-name template while preserving normal reply-based updates.
- Kept each guide slot's level, pet, animal name, rank, weapons, passives, and weapon rank on one compact composition row.
- Fixed ranked standard animal aliases such as `gfish` resolving to nonexistent emoji keys instead of the existing base-animal emoji.
- Preserved editable displayed authors and emoji-variable rendering in summaries, full guides, and optional slot notes.
- Closed team-template SQLite connections deterministically after every operation.
- Updated the public version to `0.14.11-beta`; no database migration or additional Discord permission is required.

## v0.14.10-beta - OwO Mail Isolation Hotfix

- Identified OwO's mailbox reward layout as the global source of false boss defeats.
- Required the real `Top 10 Damage Dealt` leaderboard structure before any OwO message can enter boss state tracking.
- Prevented mail rewards from starting cooldowns, incrementing daily boss reports, or emitting ready alerts.
- Tightened ticket snapshot classification so mail rewards are not stored as empty boss-card baselines.
- Added the exact production mail payload as a regression alongside real active and defeated cards.
- Updated the public version to `0.14.10-beta`; no database migration or additional Discord permission is required.

## v0.14.9-beta - Boss Outcome Identity and Command Safety

- Accepted legitimate OwO defeat cards published as newer replacement messages when their explicit result timestamp matches the active boss lifetime.
- Preserved the stale-card protection by rejecting older timestamps, older message IDs, results after expiry, and results without a tracked active lifetime.
- Persisted the first-seen time for each active boss and cleared it atomically with the rest of the active instance state.
- Changed the unreadable boss-HP fallback from `80000` to `100000`.
- Made compact `HAD <animal>` silently ignore unknown animals and normal sentence fragments while preserving explicit Dex not-found help.
- Preserved `squid` and `hsquid` as distinct animal identities.
- Updated the public version to `0.14.9-beta`; no database migration or additional Discord permission is required.

## v0.14.8-beta - Crocodile HP Glyph Hotfix

- Added a trusted normalized `4` template for OwO's joined `,746` rendering.
- Fixed the reported crocodile `139746` image falling back to the safe `80000` value.
- Preserved the 80% minimum per-glyph threshold instead of weakening recognition globally.
- Added the exact crocodile image as a permanent regression fixture and expanded the suite to 81 passing tests.
- Updated the public version to `0.14.8-beta`; no database migration or additional Discord permission is required.

## v0.14.7-beta - Compact HP Punctuation Hotfix

- Recognized OwO's compact five-pixel glyph created when a two-pixel thousands comma touches the narrow digit `1`.
- Fixed the reported pig `103177` and cow `125175` images falling back to the safe `80000` value.
- Kept strict punctuation structure, per-glyph confidence, leading-zero, and current-versus-maximum validation in place.
- Added both exact images as permanent regression fixtures while preserving the earlier cow and owl fixes.
- Verified all four reported HP variants above 98.3% confidence and expanded the complete suite to 80 passing tests.
- Updated the public version to `0.14.7-beta`; no database migration or additional Discord permission is required.

## v0.14.6-beta - Authoritative Boss Outcome Hotfix

- Bound every defeat or escape to a message previously observed as an active card for the current boss.
- Ignored newer completed boss copies from other channels instead of applying their old result to the active boss.
- Re-fetched known active cards after Discord edit events so partial Components V2 payloads cannot create false outcomes.
- Preserved multiple official active-card identities for the same boss while keeping one latest card for polling.
- Added regressions for untracked result copies, legitimate tracked outcomes, migrated state, and partial edit payloads.
- Updated the public version to `0.14.6-beta`; no database migration or additional Discord permission is required.

## v0.14.5-beta - Boss Status and HP Hotfix

- Fixed the new active boss card's numeric `defeated` reward counter being misclassified as a completed boss.
- Prevented the resulting false cooldown, false ready alert, stopped sticky, and repeated late-card rejection behavior.
- Added guarded self-healing when a newer official active card proves the same boss is still running.
- Extended HP OCR to split commas that touch adjacent digits in OwO's current boss-image rendering.
- Added the exact failing cow `166463` and owl `207864` images as regression fixtures.
- Updated the public version to `0.14.5-beta`; no database migration or additional Discord permission is required.

## v0.14.4-beta - Faster Smart Replace and Staff-Reviewed TapDeck Wording

- Corrected TapDeck's rules wording: the demonstrated one-tap/one-command workflow was shared with OwO's staff team and confirmed as allowed under the rules at the time; current rules remain authoritative.
- Added `teams 1` and `teams 2` as Smart Replace team-selection aliases alongside `setteam 1` and `setteam 2`, using each server's configured OwO prefix.
- Reordered mixed Smart Replace plans to begin with a required weapon command after the team scan, then interleave weapon and team actions where possible while preserving `ww` / `wuse` alternation.
- Recognizes OwO's refreshed two-animal team page as confirmation of a requested position deletion when the requested slot is absent.
- Shows an explicit confirmation-and-cooldown status before consecutive team or weapon commands instead of appearing frozen during the legitimate shared cooldown.
- Updated the public version to `0.14.4-beta`; no database migration or additional Discord permission is required.

## v0.14.3-beta - TapDeck Naming Correction

- Corrected the public command spelling to `H TapDeck` and `/tapdeck` in help, documentation, and release notes.
- Removed obsolete misspelled prefix and slash-command forms.
- Kept `H Grind` as the short descriptive alias and preserved the dynamic GitHub release resolver and download buttons.
- Updated the public version to `0.14.3-beta`; no database migration or additional permission is required.

## v0.14.2-beta - TapDeck Command Hotfix

- Replaced the TapDeck card with concise factual wording and removed the unnecessary automation comparison and cache implementation detail from the public message.
- Kept the dynamic latest-release and APK buttons unchanged.
- Changed compact team parsing so arbitrary name searches require a separator, preventing `HTapDeck` from also firing an `HT` team lookup.
- Preserved documented compact team actions such as `HTC`, `HTD`, and numbered slots such as `HT3`.
- Updated the public version to `0.14.2-beta`; no database migration or new permission is required.

## v0.14.1-beta - Confirmed Smart Replace, RNG, and TapDeck Lite

- Changed Smart replace selection to show the configured OwO commands for the current active team, Team 1, and Team 2.
- Added an owner-only **Yes, replace this team** / **No, choose again** confirmation after the official OwO team response.
- Re-fetches and reparses the latest OwO message on confirmation, so OwO's button-edited team page—not a stale first page—drives the difference-only plan.
- Uses only the remaining portion of the team cooldown after confirmation instead of always waiting another full five seconds.
- Added isolated `HRNG` / `H RNG` and `/rng` commands with inclusive one- or two-bound rolls, full integers, and K/M/B/T abbreviations.
- Added `H Grind`, `H TapDeck`, and `/tapdeck` with verified public-source and privacy links plus a daily-cached GitHub lookup for the newest TapDeck Lite APK.
- Updated `H help`, `H about`, README, tests, and the public version to `0.14.1-beta`.
- No database migration or additional Discord permission is required.

## v0.14.0-beta - Smart Team Replacement

- Replaced the saved-team **Quick replace** button with **Smart replace**.
- Added a five-minute per-user scan flow that asks for the configured OwO team display command and reads only the following official OwO team response.
- Compared all three current animal positions and exact weapon IDs with the selected saved template.
- Preserved already-correct animals and weapons instead of replaying every saved command.
- Added a deterministic position planner that directly overwrites unrelated occupants and resolves two- or three-animal swap cycles with one safe opening delete.
- Added a fail-closed message for the OwO edge case where moving the only remaining team animal would require a temporary pet.
- Interleaved each changed animal's weapon equip immediately after its team add, using the five-second team-cooldown window for faster guided restoration.
- Alternated all generated weapon equips `ww` / `wuse` / `ww`, including Smart replace, Exact reset, and the public **All commands** packet.
- Added five-second pacing in every guided team mode only when consecutive steps share one OwO cooldown family; interleaved add/equip steps continue immediately.
- Kept **Exact reset**, **All commands**, editing, per-server OwO prefixes, guided skips/cancellation, and final team verification available.
- Updated saved-team cards, `HT help`, `H help`, `H setup`, `H about`, and README guidance for the new flow.
- Added focused coverage for exact matches, weapon-only changes, missing animals, two- and three-position cycles, custom prefixes, team-page parsing, `wuse` confirmations, and cooldown pacing.
- No database migration or additional Discord permission is required. Smart scanning uses the already-required Message Content intent.
- Updated the public bot version to `0.14.0-beta`.

## v0.13.1-beta - Guide Variables, Full Guides, and Ticket Threads

- Enlarged each active `HWD` session command with a Discord heading while keeping the exact command inline-copyable on desktop and mobile.
- Renamed public guide headings and search results to **Team Guides** while retaining owner-managed trusted-expert access controls.
- Added direct trusted-guide emoji variables for every documented weapon/passive alias, normal and ranked animal names, base stats, and ranks; the original `{w...}`, `{fp...}`, `{a...}`, `{s...}`, and `{r...}` forms remain compatible.
- Added a private **Emoji variables** reference to the trusted editor and preview warnings that preserve unknown variable text for correction.
- Updated H help, H setup, and H about so the v0.13.1 ticket-board thread support and version are visible before configuration.
- Added an optional 4,000-character Markdown full guide with a private **Full guide** button and automatic limit-safe pagination after application emojis are rendered.
- Added an additive `team_guides.db` migration; existing guides remain valid with an empty optional full-guide field.
- Expanded `/boss-ticket-channel` to accept text channels and accessible Discord threads, including public, private, and announcement threads.
- Added destination permission checks, clear locked-thread handling, and automatic reopening of accessible archived ticket-board threads before refresh.
- Added focused regression coverage for guide migrations, emoji resolution, page limits, slash-command thread types, thread permissions, and archived-thread reopening.
- Updated the public bot version to `0.13.1-beta`.

## v0.13.0-beta - Animal Dex and Trusted Team Guides

- Added a public animal catalog that learns only from strict official OwO Dex responses and stores public animal facts without retaining a requester's zoo count or source message metadata.
- Seeded the catalog with 173 Special/event animals; normal OwO Dex activity teaches the catalog silently without adding duplicate channel replies.
- Added `H animal dex <animal>`, the compact `HAD <animal>` shortcut, and `/animal-dex` without conflicting with the existing Neon weapon `H dex` command.
- Reworked animal results into one compact Reaction-style description, removed personal Count text from learned descriptions, made aliases inline-copyable, and ordered the six official stat icons as HP/ATT/PR then WP/MAG/MR.
- Added owner-managed trusted guide experts and a private modal/button editor for searchable, versioned three-animal team guides.
- Clarified inside the trusted editor that Basics supports Discord Markdown and that typed animal/weapon/passive/tier aliases resolve into visual emojis through Preview.
- Added `H guide`, `/team-guide`, `/team-guide-create`, `/team-guide-edit`, and owner-only `/guide-expert`.
- Expanded application emoji synchronization to 311 configured assets, including six official OwO base-stat icons.
- Cropped transparent padding and scaled static game artwork to fill Discord's emoji canvas. A revisioned remote-name set activates the corrected artwork without deleting the previous 305 application emojis.
- Added `H boss report` to repost the latest completed daily HIT/SKIP report for the current server, even when automatic report delivery is disabled.
- Added one stable random usable server emoji to HIT stickies, matching SKIP behavior.
- Expanded the `HW` guide with the OwO inventory plus Neon `/weapon inv check` reconciliation step.
- Added public weapon/passive reference exports and a repeatable wiki catalog importer for maintainers.
- Expanded protected backups to include `.env`, `animal_dex.db`, `team_guides.db`, and `neon_weapons.db`.
- Updated the public bot version to `0.13.0-beta`.

## v0.12.0-beta - Server Prefixes and Game Emoji Catalog

- Fixed `H help` by removing the obsolete team-cog override that exceeded Discord's 1,024-character embed-field limit.
- Added a single limit-safe, per-server-prefix-aware help guide.
- Added `/helper-prefix` and `H prefix <new prefix>` for server managers; the setting is separate from the server's OwO command prefix and is stored in the existing `team_templates.db` runtime database.
- Updated boss, setup, team, ticket, Neon dex, about, and usage-tracking command parsers to use each server's configured helper prefix.
- Added 55 standard animal emoji assets across Common, Uncommon, Rare, Epic, Mythical, Gem, Legendary, Fabled, Bot, Hidden, and Distorted ranks.
- Added 29 weapon and 28 passive emoji assets from the desktop OwO Boss Command Generator project.
- Expanded startup application-emoji synchronization to 118 configured assets while reusing existing emoji names and never deleting unrelated application emojis.
- Added one random usable custom emoji from the current server to each new SKIP decision; the selected emoji persists with that boss's sticky reposts.
- Kept Patreon, Custom Patreon, and monthly Special/event animals outside this batch.
- Updated the public bot version to `0.12.0-beta`.

## v0.11.7-beta - Mobile-Friendly Dex Prompts

- Removed **Copy first command** and **Close** from the HWD queue preview so **Start dexing session** is the only preview action.
- Removed the active-session **Copy command** button because Discord cannot copy directly to the mobile clipboard.
- Added a small instruction above every active `ww` / `wuse` command telling members to copy it and send it in the same channel.
- Kept **Skip weapon** and **Stop** available during an active dex session.
- Reworded HW step 4 to tell members to click the right arrow through every Neon weapon page, with the scan-limit note on its own line.
- Updated the public bot version to `0.11.7-beta`.

## v0.11.6-beta - Intent-Safe Setup and Dex Clarity

- Removed Guild Members and Presence from the requested Gateway intents.
- Removed all decision-role and direct-member pings from new-boss announcements; decision roles remain authorization controls for HIT/SKIP and stickies.
- Kept optional fighter-role HIT alerts as persistent messages and added clearer setup guidance for making fighter roles mentionable.
- Added `/setup-guide` and `H setup` with a server-owner checklist for channels, roles, reports, ticket boards, permissions, and the per-server OwO prefix.
- Added the setup-guide shortcut to `H help`.
- Highlighted `➡️ Click through every weapon page` in the existing `HW` guide.
- Added copy-ready HWD controls for the first queued command and every active guided step.
- Clarified the HWD preview so members understand how commands advance.
- Preserved the v0.11.5 daily reports, clean HIT/SKIP stickies, persistent fighter alerts, and failed-report retries.
- Updated the public bot version to `0.11.6-beta`.

## v0.11.5-beta - Smart Presence Pings and Daily Boss Reports

> Superseded before production deployment by v0.11.6-beta. The presence-dependent portion was removed.

- New-boss alerts now use an embed and direct-mention only online or idle members in configured boss-decision roles.
- Offline and Do Not Disturb decision helpers are not pinged.
- Active-helper lists are split into messages containing at most nine direct mentions.
- HIT/SKIP stickies now contain only `# HIT` or `# SKIP`, without the deciding member line.
- Fighter-role pings are now persistent messages separate from the self-reposting sticky.
- Added `/boss-report-channel` for Pacific-midnight reports of confirmed defeated (HIT) and escaped (SKIP) bosses.
- Failed daily reports are persisted and retried later instead of losing completed-cycle totals.
- Enabled the Server Members and Presence gateway intents required for presence-aware role membership.
- Updated the public bot version to `0.11.5-beta`.

## v0.11.4-beta - Plain Boss Stickies and Multi-Role Pings

- Changed boss decision/sticky messages from embeds/buttons to plain Discord messages.
- Added multiple boss-decision roles and multiple fighter ping roles; run the role slash command again to add another role, or omit the role to clear all.
- New boss alerts now real-ping the configured boss-decision roles and show the command options.
- `H boss hit` now real-pings configured fighter roles once per active boss and creates a plain `# HIT` sticky.
- `H boss skip` creates a plain `# SKIP` sticky without the running-person emoji.
- `H sticky` on a reply copies that note as a plain sticky, and `H sticky clear/off/on` controls the feature.

## v0.11.3-beta

- Improved boss decision stickies so they only appear after a helper chooses HIT/SKIP or sets a custom sticky note.
- Added `H sticky`, `H sticky clear`, `H sticky on`, and `H sticky off`.
- Added `/boss-fighter-role` for one-time HIT pings, and removed the running-person skip emoji.

# v0.11.2-beta

- Applied the configured OwO prefix to boss inventory and boss-ticket commands, not only team restores.
- Added a boss hit/skip decision sticky in the configured boss alert channel.
- Added `/boss-decision-role` so servers can allow a trusted boss-helper role to set hit/skip decisions.

## v0.11.1-beta

- Added per-server OwO prefix configuration for saved-team restore commands with `HT prefix <prefix>` / `H team prefix <prefix>`. Servers using `otm`, `gtm`, or another OwO prefix no longer need to edit generated team commands manually.
- Guided team setup, **All commands**, quick replace, exact reset, and the final team check now use the configured server prefix.
- Added combined Neon dex weapon filters such as `HWD dagger shield 100` and `HWD sword shield crane all`, so multiple weapon types can be cleaned in one session.
- Fixed the daily owner DM report loop so the scheduled report actually starts when the bot loads. Added `/bot-daily-report-test` for owner-only manual verification.
- Removed inviter/audit-log messaging from server insight views; server views now focus on owner, usage, activity, permissions, and safe vanity visibility.
- Updated the public bot version to `0.11.1-beta`.

## v0.10.5-beta hotfix 6

- Neon max-quality result messages from clicking Neon's reaction on a `ww` weapon-list message are now scanned and acknowledged with `🧾`.
- Rows without a green saved/exact tick are treated as dex candidates, covering orb/empowered rows that Neon does not mark with `M`.
- Guided Neon dex sessions now alternate `ww <weapon_id>` and `wuse <weapon_id>` prompts and only advance after Neon confirms the current weapon.
- Guided dex prompts were shortened to just the owner/runner label and the copyable command.
- Saved team views now include an **All commands** button for a paste-ready quick-replace command list.

## v0.10.5-beta hotfix 4

- Added owner labels to guided Neon dex prompts so multiple users can run dex sessions in the same channel without confusion.
- Added `HWD @member` and `HWD @member <filters>` so battle helpers can dex another member's scanned weapon queue.
- Linked OwO weapon replies to Neon blueprint replies where possible, so confirmed blueprints update every matching owner queue instead of only the runner's queue.
- Confirmed Neon blueprints now remove the weapon from all matching scanned queues, even when another helper sent the `ww <weapon_id>` command.

## v0.10.5-beta hotfix 3

- Changed guided Neon weapon dex sessions to post plain text `ww <weapon_id>` prompts instead of embeds for easier mobile copying.
- Added `HS` and `Hstop` as quick aliases for `H stop`.
- Forced the `H help` Neon weapon dex section to include the guided session commands and stop aliases.
- Updated the Neon setup guide copy to mention Neon's reaction.

## v0.10.5-beta hotfix 2

- Added guided Neon weapon dex sessions from `HWD` / `H dex` with a **Start dexing session** button.
- Added `H stop` to pause an active weapon dex session and continue later.
- Clarified Neon weapon stats with a scanned/no-action bucket so counts add up cleanly.
- Updated `H help` copy for the guided dex flow.

# Changelog

## 0.10.5-beta

- Added a Neon weapon scanner for public NeonUtil weapon inventory pages from bot ID `851436490415931422`.
- Added per-user Neon weapon queues for rows where Neon shows `M` / max possible quality, deduped by owner user ID and weapon ID.
- Added a visible `🧾` reaction after a Neon weapon page is scanned successfully.
- Added `H weapons / HW` with Pencilvester's Neon setup guide.
- Added `HWD`, `H dex`, `H weapon dex`, `H weapondex`, and `HW dex` to guide members through `ww <weapon_id>` dex commands, with optional weapon/passive filters such as `HWD dagger mtap sg`.
- Learns weapon/passive context from Neon filters and blueprint replies, without depending on one stable emoji ID per weapon or passive.
- Marks queued weapons saved when a member sends `ww <weapon_id>` and Neon replies with a blueprint.
- Added `H weapon stats` and `H weapon clear` for personal Neon weapon queue management.
- Expanded `HBT` so one message can look up multiple tracked members at once.
- Updated the public bot version to `0.10.5-beta`.

## 0.10.4-beta

- Added automatic boss-ticket subtraction from newly observed public OwO Top 10 battle-log UUIDs on the edited guild-boss card.
- Treats every unique public battle-log UUID as one confirmed hit, supports multiple hits by the same user, floors ticket counts at `0/3`, and never inserts users who are not already tracked in that server.
- Baselines the first observed snapshot of each boss message so restarts and mid-boss upgrades cannot retroactively subtract older visible hits.
- Keeps manual `w boss t` and `owo boss t` responses authoritative and documents that fighters outside the visible Top 10 must update manually.
- Added `HBT <name, username, mention, or user ID>` for fast current-ticket lookup with ambiguity-safe partial matching.
- Added automatic stale-entry cleanup after 48 hours without a manual check or confirmed Top 10 hit while preserving block, tracking, and nickname preferences.
- Added a one-time migration grace period for existing rows through the second upcoming Pacific reset.
- Changed guided weapon commands to target the saved animal identifier, such as `ww ALGOB8 snail`, rather than a team position.
- Added a shared prefix-response helper that falls back from a rejected Discord reply to a normal channel message.
- Added manager-only `/channel-diagnostics` for effective channel, history, embed, reaction, thread, message-management, and nickname permission checks.
- Changed only `H help` parsing so it is recognized at the start of the first non-empty line and ignores any following text.
- Added automatic SQLite tables for boss-message observations and battle-log UUID deduplication; no manual migration is required.
- Updated the public bot version to `0.10.4-beta`.

## 0.10.3-beta

- Kept the persistent ticket board sticky by continuing to send the replacement first and delete the previous message afterward.
- Added a cached ticket-board snapshot so Previous, Next, Text view, and Ping view no longer perform Discord member lookups.
- Coalesced bursts of ticket updates into one background board replacement instead of blocking every ticket response on a send/delete cycle.
- Changed nickname markers to explicit per-member opt-in; enabling the server feature no longer changes everyone automatically.
- Made HBS enable, disable, and sync actions return immediately while bulk nickname cleanup or opted-in synchronization runs in the background; saved explicit opt-ins are reapplied when the feature is enabled again.
- Added functional `🏷️` / `🔕` action reactions under successful ticket commands so the command author can enable or disable their own marker directly, while unrelated emoji reactions are ignored without message fetches.
- Reused the member object from the ticket command or interaction for immediate nickname changes, reducing individual member fetches and Discord 429 pressure.
- Limited bulk nickname synchronization to opted-in members and slowed background nickname edits to a safer bounded pace.
- Added automatic cleanup of nickname suffixes inherited from the old implicit-opt-in behavior.
- Added SQLite busy-timeout and synchronous settings plus timing logs for board navigation and replacement.
- Moved startup and Pacific-midnight board/nickname restoration into background queues.
- Updated the public bot version to `0.10.3-beta`.

## 0.10.2-beta

- Fixed large ticket-board button interactions timing out while visible-page member identities were fetched.
- Added immediate interaction acknowledgement, bounded concurrent member refreshes, and a 10-minute identity cache.
- Added an error response and detailed logging instead of silent `This interaction failed` messages.
- Reduced ticket-board pages to 15 entries so three custom ticket emojis per member remain safely below Discord embed limits.
- Activated application-owned UI emojis from `assets/ui_emojis/`; missing emojis are created automatically on startup and existing names are reused.
- Replaced ticket-board ticket indicators and guild-boss appeared, escaped, and defeated titles with the new application emojis.
- Added **My settings** controls for members to remove their own current board entry, pause ticket tracking completely, or resume tracking later.
- Added persistent per-server member tracking preferences in `boss_tickets.db`; no manual database migration is required.
- Kept nickname-marker reactions and personal show/hide controls.
- Updated the public bot version to `0.10.2-beta`.

## 0.10.1-beta

- Fixed HP extraction when three or more OwO pixel-font digits touch horizontally, including endings such as `444` and groups such as `744`.
- Replaced the old two-digit-only split with bounded dynamic segmentation for 2–6 touching digits.
- Preserved confidence checks, leading-zero rejection, and current-HP/max-HP validation.
- Added Text view and Ping view controls to paginated ticket boards.
- Text view now shows the stored display name, exact Discord account username, numeric user ID, ticket count, and update time.
- Ping view shows a clickable Discord member mention while retaining the exact account username and numeric ID.
- Prevented board mention views from notifying users.
- Added automatic identity refresh for the visible page using only known tracked user IDs; Guild Members Intent remains unnecessary.
- Added automatic SQLite migration for the new `account_username` ticket field.
- Prevented the bot's own ticket suffix from being saved as part of a member's board name.
- Added reserved UI emoji source-file names under `assets/ui_emojis/`.
- Updated the public bot version to `0.10.1-beta`.

## 0.10.0-beta

- Added optional per-server ticket nickname markers, disabled by default.
- Added Enable, Disable, and Sync nickname-marker controls to `H boss settings`, `HBS`, and `/boss-ticket-manage`.
- Added a persistent **My nickname** ticket-board button plus `/boss-ticket-nickname`, `H boss nickname`, and `HBN` for private member controls.
- Added per-server, per-member opt-out preferences so members can hide their own suffix without leaving the ticket board.
- Added `🏷️`, `🔕`, and `⚠️` reactions to successful ticket commands to indicate applied, personally hidden, or blocked-by-permissions nickname states.
- Added four Unicode ticket states: `🎟🎟🎟`, `🎟🎟▫`, `🎟▫▫`, and `▫▫▫`.
- Added Manage Nicknames permission checks and role-hierarchy checks before enabling or syncing markers.
- Explicitly skips the server owner and members whose highest role is equal to or above the bot role.
- Preserves existing server nicknames and compatible prefixes, including AFK-style prefixes from other bots.
- Restores managed nicknames when the feature is disabled or when a tracked user is removed or blocked.
- Reapplies `3/3` nickname markers during the existing Pacific-midnight ticket reset.
- Added persistent nickname configuration, personal preferences, and restoration state to `boss_tickets.db` with automatic schema creation.
- Updated `H help`, the README, and the privacy policy for the optional nickname feature.
- Added enabled nickname-marker server counts and personal opt-out counts to `/bot-stats`.
- Updated the public bot version to `0.10.0-beta`.

## 0.9.0-beta

- Replaced multi-message ticket boards with one paginated message using Previous and Next buttons.
- Added persistent ticket-page navigation that continues working after bot restarts.
- Added `H boss settings`, `HBS`, and `/boss-ticket-manage` for visual ticket-user administration.
- Added Remove from list, Block tracking, and Unblock actions.
- Added per-server blocked-ticket-user storage and prevented blocked users from being recorded.
- Kept `/boss-ticket-remove` for direct removal by Discord user ID or mention.
- Increased the personal team-template limit from 25 to 100.
- Added 25-item pagination to the `HT` template selector so all 100 slots remain accessible.
- Improved `H boss cd`, `H boss cooldown`, and `/boss-cooldown` reconciliation to prevent completed bosses from appearing active again.
- Added an unconfirmed status when the tracked OwO boss message is unavailable instead of reporting a possibly stale active boss.
- Updated `H help` to remove obsolete aliases and document only current commands.
- Updated the public bot version to `0.9.0-beta` and added ticket-management usage statistics.

## 0.8.0-beta

- Added the public `H about` and `/about` project profile identifying Hassaan as the developer.
- Added a clear bot description and a persistent Discord presence pointing users to `H help`.
- Added owner-only `/bot-stats` and `/bot-servers` commands.
- Added persistent `bot_stats.db` storage for active/historical servers and aggregate feature usage.
- Added private developer notifications when the bot joins or leaves a server.
- Added server reach, approximate member counts, saved-template counts, ticket-board counts, uptime, latency, database sizes, and usage summaries.
- Added `PRIVACY.md` and `TERMS.md` for public deployment.
- Added a production DigitalOcean deployment guide, hardened systemd service, and SQLite-safe backup script.
- Updated `.env.example` with developer, repository, support, description, and owner settings.
- Updated `.gitignore` to protect the operational statistics database and local backups.
- Includes the complete ticket-tracking, renamed-pet, team-update, missing-weapon, zero-ticket, reset, and admin-removal improvements developed after v0.6.2.

## 0.7.4-beta

- Changed the Pacific-midnight reset to keep previously tracked members and replenish each entry to `3/3`.
- A later OwO ticket check replaces the reset value with the user's real reported count.
- Added `/boss-ticket-remove` for server managers to remove a stale member by Discord user ID or mention.
- The persistent ticket board is replaced immediately after an admin removes an entry.
- Updated ticket-board wording to explain the reset behavior.

## 0.7.1-beta

- Fixed ticket responses being armed but not recorded when OwO's Components V2 text was missing from the high-level message object.
- Added bounded raw-message fallback reads only for explicitly awaited ticket responses.
- Added `on_raw_message_edit` handling for OwO ticket responses that finish rendering through an edit.
- Broadened ticket-count parsing to support both `3/3 boss tickets` and `3/3 tickets` wording.
- Increased the pending ticket-response window from 25 to 60 seconds.
- Added manual ticket-list commands: `H boss list`, `H boss t`, `HBL`, and `/boss-ticket-list`.
- Added ticket-board refresh logs showing entry and page counts.
- Updated `H help` with the new ticket-list commands.
- Replaced the accumulated README with a single cleaned and current guide.

## 0.7.0-beta

- Added persistent per-server guild-boss ticket tracking.
- Added `/boss-ticket-channel` for choosing the ticket-board channel.
- Added automatic capture of `owo boss t`, `owo boss ticket`, `w boss t`, and `w boss ticket` results.
- Added persistent paginated ticket boards containing usernames, Discord IDs, reported ticket counts, and update times.
- Added automatic daily ticket replenishment at `America/Los_Angeles` midnight with DST-safe Discord timestamps.
- Added local SQLite storage in `boss_tickets.db`.
- Added team-template validation for missing positions.
- Stopped silently dropping animals that do not have an equipped weapon.
- Added an explicit Save without weapons / Cancel confirmation flow.
- Added `HT U <number or name>`, `HTU`, and `H team update` for updating an existing stable template slot from a fresh OwO team page.
- Added before-and-after summaries after template updates.
- Updated restoration packets so positions without a saved weapon omit only the unavailable `ww` command.
- Extended `H help` with boss-ticket tracking instructions.

## 0.6.3-beta

- Fixed team templates for renamed pets by reading the animal's OwO emoji alias instead of the visible custom nickname.
- Normalized rank-prefixed standard aliases such as `gfish`, `gspider`, `llion`, `deagle`, and `hlizard` to normal OwO command names.
- Preserved unknown custom and event pet emoji aliases exactly rather than incorrectly replacing them with the displayed nickname.
- Added support for both Discord emoji payload forms: `<:name:id>` and pasted `:name:` text.
- Updated `HT help` to explain that emoji identity is used when saving teams.

## 0.6.2-beta

- Removed the artificial delay between confirmed guided setup steps.
- Interleaved animal-add and weapon-equip commands for faster team switching.
- Added `HS`, `H skip`, `H escape`, and `HT skip` guided-step shortcuts.
- Added owner-only **Skip step** and **Cancel** buttons to each guided prompt.
- Added live handling for OwO's short-lived `This animal is already in your team!` error.
- Simplified duplicate-animal recovery with `wtm d <animal>` before retrying the add command.
- Added occupied-position handling while keeping the current step active.
- Treated already-equipped weapon responses as successful steps.
- Added optional cleanup of completed user command messages after OwO responds.
- Preserved concurrent guided sessions by server, channel, and user.
- Expanded the project credits to recognize Pencilvester's original saved team-template with weapon-ID idea.

## 0.6.1-beta

- Increased the personal team-template limit from 10 to 25.
- Added stable numbered slots from 1–25 for every user's templates.
- Added automatic migration for existing `team_templates.db` files.
- Added `HT`, `HTM`, `HT 3`, and `HTM 3` shortcuts.
- Added compact create commands such as `HT C <name>` and `HTC <name>`.
- Added deletion by number or name using `HT D`, `HTD`, and full commands.
- Added guided Quick replace and Exact reset sessions.
- Guided mode waits for the user's exact command and OwO's confirmation before continuing.
- Added a five-second safety delay between confirmed steps.
- Added retry behavior when OwO reports a cooldown or does not confirm a step.
- Added concurrent guided-session handling for multiple users and channels.
- Added `HT cancel` to stop an active guided session.
- Added a final `wtm` verification prompt after setup completes.
- Kept rotating file logs; SQLite remains dedicated to structured template data.

## 0.6.0-beta

- Added personal OwO team templates with a limit of 10 per user.
- Added `H team create <name>` / `H team save <name>` by replying to an OwO team page.
- Preserved exact six-character weapon IDs alongside animal names and positions.
- Added `H team` with a private dropdown-based template selector.
- Added Quick Replace and Exact Reset command packets.
- Added `H team delete <name>` and `H team help`.
- Added a save reaction to recognized OwO team pages.
- Added persistent SQLite storage in `team_templates.db`.
- Extended `H help` with team-template instructions.

## 0.5.1-beta — 2026-06-19

- Sends generated Neon commands as normal Discord messages using single-backtick inline code instead of placing them inside embeds.
- Adds a short 1.25-second outcome settling window before defeat or escape notifications.
- Serializes outcome handling per guild so simultaneous watcher and gateway events cannot send the same alert twice.
- Deduplicates completed bosses using the tracked boss expiry as a stable boss identity, even when OwO replacement messages expose slightly different result timestamps.
- Prevents a delayed result from clearing or announcing over a newer active boss.
- Reworked guild-boss discovery to avoid REST-fetching every OwO message.
- Uses gateway payloads for discovery and polls only the single tracked boss message every 15 seconds.
- Added per-guild fetch locking and staggered restored watchers to reduce Discord API request bursts.
- Updated Bleeding Gaze to use the normal blueprint order: weapon values first, Weapon Cost last.

## 0.5.0-beta — 2026-06-18

- Added rotating file logs in `logs/bot.log`.
- Added `H help` with a focused command and setup guide.
- Added `H boss cd` and `H boss cooldown` public status commands.
- Active-boss status now shows the expected escape time using Discord timestamps.
- Added automatic new-guild-boss announcements in the configured alert channel.
- New-boss announcements include instructions to run `owo boss i` or `w boss i`.
- The latest active boss message continues to replace older status messages.
- Corrected guild-boss timing: only defeat starts a five-minute cooldown.
- Escaped bosses are marked ready immediately and can be replaced without a cooldown.
- The 15-second watcher can mark an escaped boss ready directly from the stored expiry time, even if OwO has not edited the card yet.
- Added migration cleanup for incorrect escape cooldowns saved by earlier beta builds.
- Improved outcome deduplication so a new boss can legitimately appear and end immediately after an escape.
- Preserved HP extraction, correct `1/3 → 2/3 → 3/3` ordering, cooldown persistence, and mobile-friendly command output.

## 0.4.1-beta — 2026-06-18

- Fixed touching HP digits such as `74,589`.
- Added stricter HP validation.
- Improved active-boss status handling.

## 0.4.0-beta — 2026-06-18

- Added automatic HP extraction from individual boss images.
- Added bundled digit templates for `0–9`, comma, and slash.
- Changed generated commands to mobile-friendly inline code.
- Added latest guild-boss message tracking with a 15-second watcher.
- Preserved cooldown channel and watcher state across restarts.
- Kept authoritative boss ordering based on the visible `1/3`, `2/3`, and `3/3` counter.
- Removed the Change HP button from the public workflow.
### v0.10.5-beta team lookup and confirm polish
- Team guided setup now equips saved weapons to the animal name instead of the team position.
- Added direct saved-team lookup by exact or partial name, such as `HT ddc tank boss`.
- The **All commands** team button now posts the clean command list publicly for easier copying.
- Queued unsaved empowered weapon rows that Neon lists without an `M / max_possible` marker when they do not have the green saved tick.
- Updated the combined `H help` override from the team-template cog so the public help embed shows the Neon dex commands.
- Simplified the `HW` setup wording to “click Neon's reaction” and credited Pencilvester's setup notes.

### Neon emoji context enrichment

- Learned weapon and passive context from Neon/OwO emoji names in weapon pages and max-quality reaction reports.
- Improved filtered dex lookups such as `HWD mtap`, `HWD resonance`, and `HWD dagger mtap` by updating existing queued weapon IDs with inferred context.
- Fixed passive-filtered queue lookup so matching entries are not missed just because they are outside the first quality-sorted page.

## v0.11.0-beta

### Long Neon dex sessions and skip controls

- Added long `HWD` dex sessions with optional counts such as `HWD 100`, `HWD mtap 250`, and `HWD all` up to a safe 1,000-command cap.
- Extended active dex sessions to stay alive for long runs while still advancing only after OwO and Neon confirmation.
- Added `HWD skip` plus a **Skip weapon** button to remove sold, dismantled, or missing weapon IDs from the current owner queue.
- Active dex prompts now show progress, such as `27/250`, while keeping the mobile-copyable command line short.

### Owner server navigation

- Added previous/next/refresh buttons to `/bot-servers`.
- Server rows now show the current Discord server owner ID/mention so the developer can better understand where the bot is being used.
- The server list still avoids creating invite links automatically; it only displays an existing vanity code when Discord exposes one.

### v0.11.0-beta phase 2A - Server insight controls
- Added per-server command usage breakdowns in `bot_stats.db` for future operational review.
- Added `/bot-server server_id:<id>` for owner-only server detail views.
- Added safe invite-trail tracking for future joins when Discord audit logs expose the bot inviter.
- Kept server invites safe: no automatic invite creation for random servers.
- Added a daily owner DM report with reach, movement, usage, and low-use server review signals.

### v0.11.0-beta — phase 2B team editor and order controls
- Added saved-team editing with buttons and modals for each animal/weapon position.
- Added `HTE <team>` / `HT edit <team>` to open a saved team editor without recreating the template.
- Added `HT rename`, `HT move`, `HT swap`, and `HT order` for saved-team naming and ordering.
- Added an **Edit order** button to the saved-team list; Discord does not support true drag-and-drop in bot messages, so the helper uses controlled move/swap actions instead.
