# v0.16.31-beta — Boss responsiveness, encounter locks and HP pairs

Release scope: performance and single-command HP pairs. Destructive moderation and AutoMod stay off in production.

## Behavior

- `h boss lock` and `h boss unlock` use the configured Helper prefix. Only administrators and members with a configured decision role ID qualify. The lock starts off, requires a fresh active status and a three-page blueprint for that occurrence, and follows the original escape timestamp across restarts. A confirmed defeat, escape, expiry, replacement or staff unlock releases it.
- Test guilds only: `BOSS_LOCK_GUILDS` gates deletion. Re-fetch up to 256 indexed displays; reconcile at most 32 accessible channels/active threads × 25 recent messages once per encounter (up to 64 extra candidates). No claim of complete coverage. Require View Channel, Read Message History, Send Messages (including threads) and Manage Messages. Re-fetching reduces but cannot eliminate the Discord edit/delete race.
- `BOSS_AUTOMOD_GUILDS` separately gates optional whole-command blocking, requiring Manage Server. Match `owo boss`, `owo boss i` or the configured OwO prefix with optional whitespace. Leave ticket, battle and unrelated commands alone. Only remove helper-owned rules. Offline cleanup may require staff intervention. A moderated encounter with no confirmed result expires as unresolved, not as a recorded escape.
- Blueprints, status replies and lock notices now contain a single copyable command with `-hp 350920/536006 292302/487325 274259/458088 -m`. Preserve weapon arguments and update current HP only. Use OCR or explicit maxima, never initial remaining HP. If a complete command cannot be verified, ask for a retry. Format based on a supplied example; no live Neon response claimed.

## Performance

Synchronous glyph scoring and config writes stalled the gateway. Repeated prefix queries, overlapping status work and duplicate Neon processing added avoidable traffic. This change uses cached glyph comparisons, bounded background OCR, shared downloads and content-keyed results, prefix invalidation and single-flight reads, serialized atomic saves with fsync, staggered watchers and fewer unnecessary REST fallbacks.

Initial PR Windows replay against `8b6c443`, **median / p95 milliseconds**. Final correction replay below. These are not production response times.

| Stage | 320 before | 320 after | 1,000 before | 1,000 after |
|---|---:|---:|---:|---:|
| Inventory command | 1339.64 / 1488.10 | 10.65 / 15.21 | 1356.49 / 1748.72 | 11.22 / 15.60 |
| Unrelated chat | 1339.69 / 1488.05 | 1.97 / 3.75 | 1356.35 / 1748.64 | 2.08 / 3.95 |
| Event-loop delay | 1410.19 / 1844.72 | 10.12 / 21.85 | 1392.61 / 1843.54 | 4.07 / 13.84 |
| Simulated download incl. scheduling | 1142.44 / 1499.16 | 14.86 / 17.74 | 1144.53 / 1553.30 | 8.68 / 17.97 |
| Image incl. queue and download | 1527.69 / 1908.74 | 15.15 / 102.98 | 1525.75 / 2029.59 | 9.15 / 20.52 |
| Direct OCR, no image-result cache | 354.06 / 696.23 | 60.03 / 79.27 | 367.37 / 634.47 | 60.80 / 80.41 |
| Three images + command build | 4091.72 / 4737.76 | 36.83 / 335.53 | 4066.53 / 5135.75 | 31.40 / 43.12 |
| Awaited config save | 2.85 / 3.73 | 5.49 / 45.95 | 4.73 / 6.83 | 12.14 / 17.02 |

| Workload total | 320 before → after | 1,000 before → after |
|---|---:|---:|
| Wall seconds | 35.922 → 0.728 | 112.559 → 1.643 |
| CPU seconds | 36.047 → 0.469 | 114.406 → 0.953 |
| Process peak working set MiB | 67.5 → 58.5 | 71.1 → 59.9 |
| Prefix SQLite connections | 320 → 80 | 1,000 → 250 |
| Mock image GETs | 96 → 94 | 300 → 298 |

Run `python scripts/benchmark_boss.py` locally; set `BOSS_REPLAY_ROOT` to an isolated baseline checkout to replay the same script there. Batches of 40 messages (10 inventory commands, 30 chat; warm Helper prefixes, cold OwO lookups) compete with four three-page jobs, a 5 ms timer, then one save. The runs cover 32 and 100 blueprints respectively, using five repeated real fixture images, a simulated 5 ms download and synthetic parsed weapon parts. Direct OCR uses 15 separate calls per size and can reuse glyphs. The larger replay benefits from more cache hits; unique live images, Discord REST latency, message parsing and other cogs will change the results. Totals exclude the separate OCR probe. Durable saves cost more and snapshot copying still runs on the loop. No live Discord calls in this benchmark.

## Validation and release gate

- [x] `python -m unittest discover -s tests -q`: 328 passing, including mocked multi-channel and cross-guild events, denial, duplicate cleanup, restored state, HP freshness and image fixtures.
- [x] Final quick replay at 320 / 1,000 guilds: command p95 19.30 / 31.48 ms; event-loop p95 17.71 / 15.61 ms; uncached OCR p95 96.07 / 100.23 ms.
- [ ] Before moderation enablement: test real Discord permissions, cards, AutoMod cleanup, lock/restart/release and unaffected mail/results in isolated guilds. No destructive community tests.
- [x] Release authorized without live Neon confirmation, with both moderation gates off. Validate backups, pin merged SHA, check gateway, resources and logs at restart, +5 and +15 minutes.
