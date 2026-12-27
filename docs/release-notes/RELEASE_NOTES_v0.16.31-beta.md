# v0.16.31-beta — Boss responsiveness, encounter locks and HP pairs

Review candidate. No new hosting, dependency or database migration required. Production rollout is a separate approval.

## Behavior

- `h boss lock` and `h boss unlock` use the configured Helper prefix. Only administrators and members with a configured decision role ID qualify. The lock starts off, requires a fresh active status and a three-page blueprint for that occurrence, and follows the original escape timestamp across restarts. A confirmed defeat, escape, expiry, replacement or staff unlock releases it.
- The helper checks up to 64 indexed OwO displays per guild and responds to gateway creates/edits. It verifies identity and permissions before removal. It does not intercept user commands, prevent fights or scan arbitrary history. Grant View Channel, Read Message History, Send Messages (including threads where needed) and Manage Messages. Repeated requests share a notice for 30 seconds.
- Delivered status snapshots can still feed tracking. Deleted cards cannot receive future edits; new cards, mail and outcomes remain important. Without an observed outcome the original expiry is the fallback. Deletion is irreversible. Test in an isolated guild before enabling.
- Blueprints and lock notices show ordered HP pairs above the independently copyable command. Example: `1/3  300,000 / 300,000`, `2/3  125,000 / 300,000`, `3/3  0 / ?` and numeric `-hp 300000 125000 0 -m`. Numeric arguments match a successful Neon exchange. Slash notation inside the command is unverified. Missing current HP is labeled when using the existing 100,000 placeholder. Legacy commands stay usable but do not authorize a lock.

## Performance

Synchronous glyph scoring and config writes stalled the gateway. Repeated prefix queries, overlapping status work and duplicate Neon processing added avoidable traffic. This change uses cached glyph comparisons, bounded background OCR, shared downloads and content-keyed results, prefix invalidation and single-flight reads, serialized atomic saves with fsync, staggered watchers and fewer unnecessary REST fallbacks.

Local Windows replay against `8b6c443`, **median / p95 milliseconds** (nearest-rank p95). This measures the boss listener and processing stages, not production response time.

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

- [x] `python -m unittest discover -s tests -q`: 322 passing, including mocked multi-channel and cross-guild events, denial, duplicate cleanup, restored state, HP freshness and image fixtures.
- [x] Offline concurrent replay at both sizes.
- [ ] Controlled Discord test guild with isolated bot/data: verify real OwO payloads, Neon paste, permissions, lock/restart/release, tracker behavior after removal and unaffected mail/results. Do not use production channels.
- [ ] Review and explicit production approval. Back up and validate state before rollout; monitor gateway health, rate limits, resources and commands after startup.
