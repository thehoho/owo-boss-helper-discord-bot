# OwO Boss Helper

A community Discord bot for OwO guild bosses. It generates Neon battle commands, tracks boss cooldowns and tickets, and helps players save teams and plan pet XP.

[Find the bot on Top.gg](https://top.gg/bot/1516054547456458952) · [Changelog](CHANGELOG.md) · [Full reference](docs/REFERENCE.md)

## Get started

Run `/setup-guide` in a server with the bot. The default text prefix is `h`; server managers can change it with `/helper-prefix`.

| I want to… | Start here |
| --- | --- |
| See boss wins and damage rankings | `h top` or `/boss-leaderboard` |
| Set alerts for boss rewards | `/boss-notify` |
| Browse team guides | `h guide` or `/team-guide` |
| Forecast pet levels or set Knowledge reminders | `/xp-calc` or `/xp-reminders` |
| Track my own XP and boss rewards | `/grinding-report` (optional) |
| Set up weapon dexing with Neon | `hw` |

## Boss cards and blueprints

Show a fresh `owo boss` status, then open all three `owo boss i` pages. Copy the single Neon command including `-hp 350920/536006 292302/487325 274259/458088 -m`. If HP cannot be verified the helper asks you to retry.

Boss moderation is available on all servers using the hosted bot. After showing an active `owo boss` card, administrators or configured decision roles can use `h boss lock` and `h boss unlock` with their server's Helper prefix. The lock includes the current Neon blueprint if available. See [permissions and limitations](docs/REFERENCE.md#temporary-boss-lock).

## Documentation

- [Full reference](docs/REFERENCE.md) — commands, permissions, setup, storage, and contributor details.
- [Deployment guide](DEPLOYMENT_DIGITALOCEAN.md) — self-hosting on a Linux VPS.
- [Release-note archive](docs/release-notes/README.md) — detailed historical notes. Use the [changelog](CHANGELOG.md) for recent changes.
- [Privacy](PRIVACY.md) · [Terms](TERMS.md) · [MIT license](LICENSE)

Maintained by **Hassaan**. This is an independent community project, not affiliated with Discord, OwO Bot, or NeonUtil.
