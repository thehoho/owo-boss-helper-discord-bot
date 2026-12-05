# Historical README notes

These sections preserve release-specific material from the former front page. For the current project overview, see the [README](../../README.md).

## v0.16.22-beta notes

Top.gg vote DMs now follow the compact style used by familiar OwO utilities: the thank-you message keeps only totals and the next-vote time, while the reminder is a single line with vote and opt-out buttons. See [Compact Top.gg vote messages](RELEASE_NOTES_v0.16.22-beta.md).

## v0.16.20-beta notes

Approved Top.gg votes are now imported every minute and acknowledged by DM. Each message confirms the vote's weight, the member's cumulative recorded votes and points, and when the next vote becomes available. A persisted acknowledgement marker prevents duplicate messages across restarts, while expired historical votes remain counted without generating old notifications. See [complete Top.gg vote acknowledgements](RELEASE_NOTES_v0.16.20-beta.md).

## v0.16.19-beta notes

OwO Boss Helper now has an optional Top.gg voting panel through `H vote`, `HV`, and `/vote`. Voting never unlocks or limits features. The panel shows each member's recorded votes and vote points, links directly to Top.gg, and offers a global opt-in reminder. An enabled reminder sends one DM when the latest vote becomes available again, never repeats when ignored, and always includes a one-click opt-out.

The Top.gg integration stores deduplicated vote events, periodically imports authenticated vote history, and publishes the bot's current server count without opening a public webhook port. Vote syncing starts when `TOPGG_TOKEN` is configured after Top.gg makes the project API available. See [optional Top.gg voting and reminders](RELEASE_NOTES_v0.16.19-beta.md).

## v0.16.18-beta notes

Saved XP models now include how often Knowledge is equipped: always, or every 10, 50, 100, 500, or 1,000 battles. The same persisted plan powers both Team XP's **Your model** estimate and the full level forecast, while combined Knowledge quality now supports up to 30%. Forecast pages show 20 lines by default, name all three pets in the table header, and no longer include the separate stats control or redundant max-Knowledge line.

Plain `H guide` and `/team-guide` now open on categories only; selecting a category then reveals its teams. `Boss`, `Streak`, and `Breaker` are prioritized as the general categories, a team can remain in several categories, and direct name, weapon-alias, category, and author searches continue to work. See [saved Knowledge plans and category-first guides](RELEASE_NOTES_v0.16.18-beta.md).

## v0.16.17-beta notes

The bot owner can now place a Discord server ID on a persistent denylist. A denied server cannot keep the helper: every future invite receives a best-effort access-denied notice and the bot leaves automatically. Only the configured `BOT_OWNER_ID` can ban, unban, or view denied servers. See [persistent server access control](RELEASE_NOTES_v0.16.17-beta.md).

## v0.16.16-beta notes

The configured bot owner can now disconnect the helper from a specific server with `/bot-leave-server`. The command validates the exact server ID, displays a private server preview, and requires a red confirmation button before it calls Discord's leave-server action. See [owner-controlled server removal](RELEASE_NOTES_v0.16.16-beta.md).

## v0.16.15-beta notes

Knowledge reminders now use one global profile per member. Enable the reminder or save normal/Knowledge weapons in one server, then grind in any other server shared with the helper using the same status, interval, presets, streak state, and switch-back flow. Existing server-scoped profiles migrate automatically, preserving the newest settings and newest available presets. See [global Knowledge reminder profiles](RELEASE_NOTES_v0.16.15-beta.md).

## v0.16.14-beta notes

Knowledge reminders now recognize OwO's `fight` alias in both spaced and compact forms, including `owo fight`, `owofight`, and the server's configured prefix such as `w fight` or `wfight`. These commands now arm the same member-specific result tracking already used by `owo b` and `owo battle`. See [OwO fight reminder compatibility](RELEASE_NOTES_v0.16.14-beta.md).

## v0.16.13-beta notes

Saving normal or Knowledge weapon presets no longer silently disables an enabled milestone reminder. `H reminders`, `/xp-reminders`, and the Team XP bell now preserve the same explicit Enable/Disable choice; changing a preset only cancels an unfinished switch-back step. Save confirmations display the retained status, and successful milestone/restore prompts are now recorded for production diagnostics. See [Knowledge reminder state consistency](RELEASE_NOTES_v0.16.13-beta.md).

## v0.16.12-beta notes

The private Knowledge setup card now uses the bot's registered Knowledge emoji in its title and instructions, matching the Team XP button instead of showing a generic brain. See [Knowledge emoji consistency](RELEASE_NOTES_v0.16.12-beta.md).

## v0.16.11-beta notes

Knowledge-switch reminders now work with or without saved weapon presets. Members without presets receive simple switch-now and switch-back prompts, while members with matching normal and Knowledge presets still receive ready-to-copy commands. The Knowledge button now explains two setup methods: enter weapon IDs manually or save the weapons shown on a fresh equipped team page. See [optional Knowledge presets](RELEASE_NOTES_v0.16.11-beta.md).

## v0.16.10-beta notes

`H XP` now states the positive scope rule directly: its multiplier applies only to battle XP on the primary team. `H Grind`, `H TapDeck`, and `/tapdeck` now describe TapDeck Lite's current 40-key customization, timing controls, guarded slash-command support, and optional clipboard history. The card now uses Google Play as its only installation path and no longer performs a GitHub release lookup. See [XP scope and TapDeck update](RELEASE_NOTES_v0.16.10-beta.md).

## v0.16.9-beta notes

`H XP` now uses shorter, natural B2-level wording and presents the 1K/10K Knowledge results in a compact aligned table. The table explicitly describes direct extra XP for one Knowledge-equipped pet and identifies the values in parentheses as switch counts. Calculation logic is unchanged. See [clearer H XP guide](RELEASE_NOTES_v0.16.9-beta.md).

## v0.16.8-beta notes

`H XP` now shows the nonlinear 15% Knowledge-switch benefit per pet at both 1,000 and 10,000 streak, with explicit units and switch counts. `/xp-calc` adds a maximum-streak horizon (default 10,000), keeps current streak responsible for the battle-XP average, and calculates each 10/50/100/500/1,000 switching plan from streak zero through that horizon. See [extended XP simulations](RELEASE_NOTES_v0.16.8-beta.md).

## v0.16.7-beta notes

XP calculator settings now persist per user and automatically power a separate saved-model estimate in every future Team XP panel, while the unchanged baseline remains visible for comparison. `H XP` and Team XP also visibly credit Heather's original Pet EXP guide at `owo.bwep.net/exp/`. See [persistent XP model](RELEASE_NOTES_v0.16.7-beta.md).

## v0.16.6-beta notes

The Team XP panel now keeps XP Calculator labeled while presenting normal preset, Knowledge preset, reminders, and save-team help as four compact icon-only controls on the same row. The normal icon captures the current weapon set immediately; the Knowledge form keeps current weapon IDs visible while accepting replacements; and the save icon privately explains the direct team-import command. See [compact Team XP controls](RELEASE_NOTES_v0.16.6-beta.md).

## v0.16.5-beta notes

Forecast rows now use Discord's native `🆙` and `⬛` emojis with visible separators between all three pets. Every Settings input is optional, Maximum streak and Knowledge quality have independent fields, forecast line count is configurable again with a 20-line default, and each field displays its active value plus a helpful placeholder. See [forecast layout refinements](RELEASE_NOTES_v0.16.5-beta.md).

## v0.16.4-beta notes

The team level forecaster now uses a compact, percentage-free progression table with optional pet statistics and streak columns. One Settings form controls activity, fixed and hunt XP, tie and loss rates, maximum streak, and Knowledge quality; initial activity values are zero so members enter their own assumptions. Losses reset projected streaks, the footer keeps every active assumption visible in one line, and each pet explains Knowledge's actual additive multiplier and effective benefit. See [compact XP forecasting](RELEASE_NOTES_v0.16.4-beta.md).

## v0.16.3-beta notes

The OwO-team reaction now returns one persistent, non-mentioning Team XP panel containing the next-level forecast. Its calculator opens a paginated full-team level forecaster with editable activity, fixed XP, hunt XP, tie rate, maximum streak, Knowledge quality, and line count, plus six dynamically switchable Knowledge plans. Normal weapons are captured from the team card; Knowledge weapon IDs are entered directly. See [interactive team XP forecasting](RELEASE_NOTES_v0.16.3-beta.md).

## v0.16.2-beta notes

Team XP forecasts now read `Current Streak` from OwO's embed footer as well as its main content, preventing the accidental streak-0 fallback. The private team panel uses familiar Stats, Abacus, sword, Knowledge, bell, and save icons. See [OwO footer streak parsing](RELEASE_NOTES_v0.16.2-beta.md).

## v0.16.1-beta notes

XP forecasts now derive expected XP per battle directly from the current streak instead of asking members to understand or enter an average. Team results use a compact three-pet layout, recalculate catch-up as each level changes, support optional fixed daily XP separately from battle XP, and use the bot's existing pet, calculator, weapon, reminder, and Knowledge application emojis. See [streak-aware XP forecasts](RELEASE_NOTES_v0.16.1-beta.md).

## v0.16.0-beta notes

Pet-XP tools now explain the verified level, streak, catch-up, and Knowledge formulas through `H XP` / `H EXP`; `/xp-calc` forecasts custom level ranges, activity, and milestone-switch benefits. The existing helper reaction under an OwO team page now opens a team-aware forecast, calculator, normal/Knowledge preset capture, and opt-in reminders for every 10, 50, 100, 500, or 1,000 wins. Reminder state survives restarts, ties keep Knowledge equipped, and a win or loss produces the normal restore commands.

The reliability pass removes an unnecessary Discord message fetch from rapid Neon edits, safely contains missing-channel-permission failures, fixes `/boss-notify` responses without a confirmation view, acknowledges heavier team interactions immediately, and reduces active-boss safety polling to five minutes while preserving immediate gateway updates. See [XP switching and reliability](RELEASE_NOTES_v0.16.0-beta.md).

## v0.15.10-beta notes

The Full Guide button now opens one-page guides without passing an invalid empty view, while multi-page guides keep their private pager. Guild-boss reliability now prefers complete gateway edits, collapses duplicate fetches from the same edit burst, preserves distinct edit versions, and moves the safety poll from every 15 seconds to once per minute. Immediate gateway updates and the one-minute reconciliation fallback remain active. See [guide and Discord request reliability](RELEASE_NOTES_v0.15.10-beta.md).

## v0.15.9-beta notes

Smart Replace now accepts OwO's compact team-change confirmation, so successful delete/add steps advance without getting stuck. Standard `w` and `owo` boss-ticket aliases work regardless of a server's saved custom OwO prefix, preserving the existing automatic control reaction after a valid ticket response. A tracked member's first newly visible Top 10 battle-log UUID now updates their tickets immediately and remains UUID-deduplicated.

The guide tutorial now presents the usual `weapon + passive @ rank` syntax, keeps advanced multi-passive setups available, and explains special animals without publishing internal capacity details. See [reliable team steps and ticket tracking](RELEASE_NOTES_v0.15.9-beta.md).
## v0.15.8-beta notes

Guide authors now have a complete tutorial through `H guide help`, `H help guide`, and `/team-guide-help`, covering composition syntax, Markdown, emoji variables, Animal Dex aliases, previewing, and publication.

The private editor now auto-saves durable SQLite drafts and can resume after refreshes, timeouts, restarts, accidental closes, and duplicate-alias errors. Special animals referenced by exact saved Dex names or aliases are prepared on demand from official OwO Dex artwork; the bot never bulk-uploads the animal library and preserves 500 application-emoji slots. See [durable guide authoring and on-demand special animals](RELEASE_NOTES_v0.15.8-beta.md).
## v0.15.7-beta notes

Pacific-midnight ticket resets now update every active, opted-in nickname to `3/3`, even if another event normalized the database before the reset worker ran. The nickname pass runs before ticket-board refresh fan-out and isolates failures per server.

Guided Neon weapon dex sessions are now collaborative: another helper can paste the exact displayed `ww` / `wuse` command, and the original session advances after OwO and Neon confirm that weapon. Already-saved confirmations also move forward. See [reliable resets and collaborative dexing](RELEASE_NOTES_v0.15.7-beta.md).

## v0.15.6-beta notes

`H sticky` now uses the bot's existing emoji catalog instead of importing external server emojis. Put a supported name inside braces—such as `{sword}`, `{crit}`, `{taunt}`, `{dog}`, `{mythical}`, or `{hp_stat}`—then reply to the note with `H sticky`. The saved note renders the same portable application emojis already used by guides, without consuming another emoji slot.

Use `/guide-emojis` to browse and search every available weapon, passive, effect, animal, rank, stat, exact key, and alias. Unknown variables remain readable text and are listed in the save confirmation. See [existing bot emojis in sticky notes](RELEASE_NOTES_v0.15.6-beta.md).

## v0.15.5-beta notes

**Superseded by v0.15.6-beta:** automatic external-emoji imports were removed in favor of the bot's existing emoji variables.

`H sticky` can now keep custom emojis from other servers visible. When the bot cannot use a source server's emoji directly, it downloads that Discord emoji and creates one deduplicated application-owned copy, which Discord lets the bot render anywhere. Usable emojis from the current server and all Unicode emojis remain unchanged.

Each note may contain up to 20 unique external custom emojis. The bot reserves capacity for its core guide and UI assets, and a failed import never replaces the existing sticky. See [portable sticky emoji notes](RELEASE_NOTES_v0.15.5-beta.md).

## v0.15.4-beta notes

Boss notification commands now accept both spaced and compact forms, such as `H boss notify` and `Hboss notify`, while continuing to respect each server’s configured helper prefix.

TapDeck Lite’s `H Grind`, `H TapDeck`, and `/tapdeck` card now leads with its Google Play listing. The latest GitHub APK, release notes, public source, and privacy links remain available as fallbacks and transparency resources. See [command alias and Google Play notes](RELEASE_NOTES_v0.15.4-beta.md).

## v0.15.3-beta notes

The battle-effect catalog now contains all 22 supplied current icons, including Exposed, Frostbite, Heavy Arrow, Pest, Sacred Ward, Sin, Spellskin, Stoneskin, Tether, and Virtue. They are portable application emojis available to guide variables, `/guide-emojis`, and owner replacement tools.

`H guide` and `/team-guide` category filtering and private guide opening now acknowledge Discord before rebuilding or reading, eliminating the dropdown “application did not respond” failure. See [effect completion and guide interaction notes](RELEASE_NOTES_v0.15.3-beta.md).

## v0.15.2-beta notes

When an official active guild-boss card appears outside the configured boss channel, the bot now follows its generated command with one separate copy of the current HIT, SKIP, or custom sticky decision. The configured-channel sticky is unchanged, and later exact-HP edits update only the command instead of repeating the guidance.

`H guide` and `/team-guide` now open a category browser generated from the categories already saved on guides. Battle effects are available as portable application emojis in guides, including `{taunt}`, `{poison}`, `{freeze}`, and explicit `EF_` variables. See [cross-channel guidance, effect icon, and guide browser notes](RELEASE_NOTES_v0.15.2-beta.md).

## v0.15.1-beta notes

`H boss notify` now opens a complete, prefix-aware notification guide and the main `H help` overview points members to it. The public reward shortcuts are `WS` (weapon shards), `WC` (weapon crates), `BWC` (boss weapon crates), and `XP`; the older `crate` and `bcrate` shorthand is no longer accepted.

Plain `X2` watches for any doubled reward. Members can now target one doubled reward with `WS X2`, `WC X2`, `BWC X2`, or `XP X2`. The same choices are available in `/boss-notify`, including recurring or current/next-boss-only scope and individual disabling. See [notification shortcut and guide notes](RELEASE_NOTES_v0.15.1-beta.md).

## v0.15.0-beta notes

Members can now opt into private guild-boss reward and end alerts with `/boss-notify` or the server's helper prefix. Rules support minimum weapon shards, weapon crates, boss weapon crates, or XP; any x2 reward; and defeated/escaped outcomes. Each rule can repeat for every boss or apply only to the current/next boss.

The bot asks for explicit DM consent and verifies delivery before saving the first rule. Reward cards are read locally from OwO's fixed reward image, fail closed on uncertain layouts, and are sampled up to three times per boss for consistency telemetry. Matching rules are ORed into one reward DM per member per boss. Snapshots and delivery deduplication state expire after seven days. See [notification behavior and deployment notes](RELEASE_NOTES_v0.15.0-beta.md).

## v0.14.15-beta notes

Exact boss HP now follows newly added battle-log links on the latest active OwO boss card. Components V2 link destinations are scanned directly, gateway edits update the current reply immediately, and a one-minute reconciliation pass catches missed Discord edit events. Older command replies remain in place and are never rewritten after a newer active card appears. See [refresh behavior and deployment notes](RELEASE_NOTES_v0.14.15-beta.md).

## v0.14.14-beta notes

After the bot generates a Neon boss command, every official active OwO guild-boss status card receives one copyable command reply. When battle-log links appear, the same reply is edited with the exact final enemy HP from the freshest public log. The three values use OwO's authoritative enemy-team order; older cards cannot roll HP backward, and replies survive message edits and bot restarts.

The reader supports OwO's current compressed v2 logs and both official public endpoints. Requests, response size, concurrency, cache size, command lifetime, and stored reply history are bounded. Logs outside the active boss lifetime and malformed/non-three-boss payloads are rejected. If no valid log is available, the existing 100,000/OCR command remains usable instead of being replaced with guessed data. See [exact HP behavior and deployment notes](RELEASE_NOTES_v0.14.14-beta.md).

## v0.14.13-beta notes

Verified animal aliases such as `fish`/`gfish` share one replacement target and prefer the existing high-quality Dex icon. Hidden squid remains separate. Manual replacements always win. Superseded animal `_v3` icons may be removed with the backup-first maintenance script; sole remaining artwork is retained, and old deleted IDs cannot be restored in historical messages.

Run **/emoji-replace** without arguments, or choose **Browse all pages** in the target suggestions, to open the full owner picker. Use **Next**, **Previous**, **Page** (jump to a number), categories, or search; **Replace selected** previews your change. Weapons (29), passives (28), stats (6), gameplay ranks, other icons, and selected Animal Dex artwork are reachable. The target autocomplete is limited to 25 suggestions by Discord; it is not the whole catalog.

Names use `PS_<passive>`, `W_<weapon>`, `ST_<stat>`, `AN_<animal>`, `R_<rank>`, and `UI_<icon>`. These names work in guide braces too, while previous aliases (including `BS_`) remain compatible. Existing application emojis are renamed in place with IDs and uploaded artwork preserved; remote version/hash suffixes keep historical versions distinct.

Original Discord emoji sources saved by official OwO Dex messages are imported only for regular gameplay animals (including gem, bot, hidden, fabled, and distorted) and selected specials in `data/guide_special_emojis.json`. Juan and Bee Day are the starting special selection, based on saved-guide usage. Patreon/CP animals and other specials are excluded from browsing and future uploads. Already uploaded extras are retained for historical rendering, not deleted. Manual artwork wins over Dex artwork. Missing sources keep existing packaged fallbacks. **/emoji-dex-sync** gives the owner a missing/failed-source report; `refresh:true` picks up eligible new Dex sources. See [usage and migration notes](RELEASE_NOTES_v0.14.13-beta.md).

## v0.14.12-beta notes

Phase three adds **/guide-emojis**, a searchable reference for all 312 application icons with names, aliases, exact guide variables, and enlarged previews. The guide editor's **Emoji variables** button also opens the browser.

The configured bot owner can use **/emoji-replace** with a target and either a custom Discord emoji in `source` or an original artwork attachment in `image`. Nothing changes until the owner confirms the preview. **/emoji-reset** previews restoring the packaged artwork. Replacements work across servers, survive restarts in `emoji_overrides.db`, and retain old emoji IDs so previously sent messages continue to render.

Static game icons now fill the 128×128 canvas with less padding. Small pixel art uses nearest-neighbor enlargement; larger originals are downsampled. Small supported animations stay animated. Source resolution still limits detail, and Discord controls the inline display size. See [phase-three usage and safety notes](RELEASE_NOTES_v0.14.12-beta.md).

## v0.14.11-beta notes

`HT C <name>` now has two deliberate paths. Replying to an official OwO team message imports that team exactly as before. Running it without a reply asks for confirmation; **Yes, create empty team** creates a blank editable template, while **Cancel** directs the member back to the reply-based import. Empty creation never overwrites an existing same-name template.

Public team-guide compositions now keep each slot's level, animal emoji/name, rank, weapons, passives, and weapon rank on one compact row. Ranked animal aliases such as `gfish` resolve to the existing base-animal emoji, and emoji variables in optional slot notes continue to render below their slot.

## v0.14.10-beta notes

Boss state tracking now requires OwO's real `Top 10 Damage Dealt` leaderboard layout. OwO mailbox rewards such as `You defeated a guild boss!` are ignored globally, even though they come from the official OwO account and contain recent defeat timestamps. Mail can no longer start cooldowns, increment boss reports, or trigger ready alerts.

The ticket snapshot listener uses the same boundary, while genuine active, defeated, and escaped leaderboard cards continue through the existing boss-instance and deduplication checks.

## v0.14.9-beta notes

Boss defeats published by OwO as a newer replacement message are now accepted only when their explicit result timestamp matches the currently tracked boss lifetime. Known active-card edits still work, while stale completed cards remain rejected and every boss outcome stays deduplicated. The safe unreadable-HP fallback is now `100000`.

Compact `HAD <animal>` lookups now stay silent when the animal is not in the saved Dex, preventing ordinary sentences beginning with “had” from receiving bot replies. Explicit Animal Dex commands keep their helpful not-found response. Normal `squid` and hidden `hsquid` are also preserved as separate team identities.

## v0.14.8-beta notes

HP recognition now includes OwO's alternate `4` shape inside a joined `,746` run. The supplied crocodile image reads as `139746` at high confidence while the strict glyph thresholds and safe `80000` fallback remain unchanged.

## v0.14.7-beta notes

HP recognition now handles the compact five-pixel shape produced when OwO's thousands comma touches a narrow `1`. The reported pig `103177` and cow `125175` images now scan at high confidence without weakening the safe `80000` fallback or the existing HP validation rules.

## v0.14.6-beta notes

Boss outcomes are now tied to official message identities observed while the current boss was active. Old or duplicate completed cards in other server channels can no longer end the active boss, increment the daily report, or start false cooldown/ready loops. Partial Discord edit payloads for known active cards are re-fetched before state changes.

## v0.14.5-beta notes

The guild-boss tracker now understands OwO's updated active summary and no longer mistakes a numeric `defeated` reward counter for the active boss's outcome. A newer authoritative active card can safely repair state poisoned by the old parser. HP recognition now handles commas touching adjacent digits in the current boss-image rendering, including the reported cow and owl cases.

## v0.14.4-beta notes

Smart Replace now starts mixed plans with a useful weapon command after the team scan, interleaves team and weapon work where possible, recognizes OwO's refreshed team page after a requested deletion, and visibly explains any required shared-cooldown wait. Team selection also accepts the configured equivalents of `teams 1` and `teams 2`. TapDeck's rules note now accurately records that the demonstrated one-tap/one-command workflow was shared with OwO's staff team and confirmed as allowed under the rules at the time; members must still follow current rules.

## v0.14.3-beta notes

Corrected the TapDeck name everywhere members can read or type it. The information card now opens with `H Grind`, `H TapDeck`, or `/tapdeck`; obsolete misspelled command forms were removed.

## v0.14.2-beta notes

TapDeck's information card now uses shorter factual wording, while retaining its dynamic latest-release buttons. The team-template parser now requires a separator before free-text name searches, preventing compact commands such as `HTapDeck` from also firing an `HT` team lookup; documented compact team actions and numbered slots remain unchanged.

## v0.14.1-beta notes

Smart replace now asks members to choose the current active team, Team 1, or Team 2, then confirms and re-fetches the latest OwO message before comparing it. The bot also adds an inclusive `HRNG` / `/rng` randomizer and an `H Grind` / `/tapdeck` information card for the separate open-source TapDeck Lite Android keyboard. Its download button resolves the newest APK from GitHub and caches the result for up to 24 hours.

## v0.14.0-beta notes

Saved teams now include **Smart replace**. It asks the member to show their active OwO team, compares all three animal positions and exact weapon IDs, preserves everything already correct, resolves position swaps safely, and guides only the required commands. Animal adds are immediately followed by their weapon equips to use the team-cooldown window, while weapon commands alternate `ww` / `wuse` / `ww` in both Smart replace and **All commands**.

### Guided Neon weapon dex sessions

`HWD`, `H dex`, `H weapon dex`, `H weapondex`, and `HW dex` show queued alternating `ww <weapon_id>` / `wuse <weapon_id>` commands from scanned Neon weapon pages. Select **Start dexing session** to receive one command at a time. Each active prompt displays the current command as a large Discord heading in the channel for easy mobile copying; no extra copy button is required. After the member sends the shown command, the helper waits for Neon to confirm the weapon, waits about two seconds, removes the previous prompt, and posts the next one. Use `H stop` to pause and continue later.

### Mobile-friendly dex prompts

Guided Neon dex sessions post one short command as a large Discord heading at a time, such as `ww CX9974` or `wuse CX9974`, so mobile users can tap/copy it easily. The helper advances only after Neon confirms the shown weapon, waits about two seconds, removes the old prompt, and posts the next one. Use `H stop`, `Hstop`, or `HS` to pause the session.

### Cross-user Neon dexing

Unsaved empowered weapon-crate and boss-weapon rows that Neon shows without `M` are queued when they do not have the green saved tick.

Battle helpers can run `HWD @member` or `HWD @member dagger mtap sg` to dex another member's scanned Neon queue. Guided prompts show the weapon owner's name in bold, plus the runner name when someone else is doing the dexing. When Neon confirms a blueprint, the helper marks that weapon dexed for every matching owner queue, so a weapon dexed by a helper is removed from the original owner's queue too.
### Neon max-quality reaction scans

When a user clicks Neon's reaction on an OwO `ww` weapon-list message, the helper can read the resulting Neon max-quality report. Exact/green-tick rows clear matching dex queues, and rows without a green saved/exact tick stay queued for dex even when Neon does not show an `M` marker.

### Team command export

Saved team views include an **All commands** button. It posts the complete saved-team restore list publicly so advanced users can manually choose commands without starting Smart replace.

### Neon emoji context enrichment

Neon max-quality reports and weapon pages include compact emoji names such as `raedge`, `cswarm`, `mresonance`, and `eawand`. OwO Boss Helper normalizes those names by removing rarity/frame prefixes, then stores the inferred weapon and passive context on the matching weapon ID. This makes filters like `HWD mtap`, `HWD resonance`, and `HWD dagger mtap` work even when the original queue entry was scanned as unknown.

## v0.11.0-beta notes

### Long Neon dex sessions

`HWD` supports optional session lengths for large weapon cleanups:

```text
HWD
HWD 100
HWD 250
HWD all
HWD mtap 100
HWD dagger mtap 50
HWD @member all
```

The default session remains 20 weapons. `all` and large numbers are capped at 1,000 queued commands for safety. A session still alternates `ww <weapon_id>` and `wuse <weapon_id>`, and it still advances only after OwO replies and Neon confirms the weapon.

Use `HWD skip` or the **Skip weapon** button when a queued weapon was sold, dismantled, or no longer exists. Skipping deletes that weapon ID from the owner’s dex queue; if Neon scans it again later, it can be re-added.

### Owner server navigation

The developer-only `/bot-servers` command has Previous, Next, and Refresh buttons. Each row includes the current server owner ID/mention. This identifies the current Discord guild owner, not necessarily the person who invited the bot. The bot does not create invite links automatically; if a guild already has a vanity code visible to the bot, it is shown as a hint.

### Owner server insight tools

Owner-only operational views now include `/bot-servers` for paged server reach and `/bot-server server_id:<id>` for a detailed server view. The detail view shows current owner, activity timestamps, per-command usage breakdowns, current bot permissions, and safe vanity invite visibility. A daily owner DM report summarizes active servers, new/removed servers, top usage, recent usage, and servers that may need review.

Discord does not reliably expose who invited a bot, so server insight views focus on the current server owner and actual bot usage.

### Team editor and order controls

Saved teams can be edited without recreating them from a fresh OwO team page.

- `HTE 3` / `HT edit 3` opens the editor for team #3.
- `HT rename 3 new name` renames a saved team.
- `HT rename old name to new name` renames by name.
- `HT move 8 1` moves team #8 to the top of the saved-team list and shifts the others.
- `HT swap 1 with 5` swaps two saved-team slots.
- `HT order` opens button controls for saved-team order.

The editor can update each team position's animal/pet identity and weapon ID. Weapon restore commands still equip by animal identity, not by fragile position.

## v0.11.1-beta notes

### Per-server OwO prefix for team restores

Saved-team restore commands now respect the OwO prefix used in each Discord server. The default remains `w`, so generated commands are still `wtm` and `ww` unless a server manager changes it.

Examples:

```text
HT prefix
HT prefix o
H team prefix g
```

After setting `HT prefix o`, Smart replace asks for `otm`; generated team edits use `otm ...`, and alternating weapon changes use `ow <weapon_id> <animal>` / `ouse <weapon_id> <animal>`. Only members with **Manage Server** can change the prefix, but anyone can run `HT prefix` to check the current setting.

### Combined Neon dex filters

Weapon dex filters can now include more than one weapon type in the same command. This lets members clean multiple selected categories in one guided session instead of starting separate sessions.

Examples:

```text
HWD dagger shield 100
HWD sword shield crane all
HWD @member dagger shield mtap 250
```

Weapon type filters are OR-based, while passive filters are still matched together. For example, `HWD dagger shield mtap` shows queued daggers or shields that include Mana Tap.

### Daily owner report fix

The scheduled owner DM report now starts with the bot. The owner can also run `/bot-daily-report-test` to send a report immediately for verification.
### v0.11.2-beta feedback update

- Server OwO prefixes now apply to team restores, boss inventory (`o boss i`), and boss tickets (`o boss t`).
- Boss alert channels can show a temporary hit/skip sticky while a guild boss is active.
- Managers can set a trusted role for hit/skip decisions with `/boss-decision-role`; Manage Server still works.

### v0.11.3-beta boss decision stickies

Boss alert channels now support helper-controlled stickies: `H boss hit`, `H boss skip`, `H sticky`, `H sticky clear`, `H sticky on`, and `H sticky off`. Server managers can configure `/boss-decision-role` for helpers and `/boss-fighter-role` for one-time HIT pings.
