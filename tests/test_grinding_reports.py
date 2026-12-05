import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import time

import discord

from cogs.boss_generator import BossLeaderboardView, BossGenerator, PREFIX_BOSS_LEADERBOARD_TRIGGERS
from cogs.helper_prefix import matches_helper_command
from cogs.grinding_report import (
    GrindingReports, GrindingStore, HUNT_XP_LINE, battle_pet_aliases, battle_pet_xp, boss_rewards, pet_xp, render_report,
)
from cogs.ticket_tracker import TicketStore, TicketTracker
from cogs.xp_tools import parse_battle_result, parse_team_xp_snapshot


SPIDER = "<:gspider:100000000000001>"
FISH = "<:gfish:100000000000002>"
LAVINIAMM = "<a:laviniamm:100000000000003>"


class GrindingReportsTests(unittest.TestCase):
    def test_battle_card_credits_only_pets_and_preserves_visible_bonus(self):
        embed = discord.Embed()
        embed.add_field(name="Custom team", value=(
            f"L. 63 {SPIDER} renamed pet\n`2,138 HP` {LAVINIAMM}\n"
            f"`Lvl.57` {FISH} another pet\n`1,400 HP`"
        ))
        embed.add_field(name="Enemy Team", value=f"L. 18 {LAVINIAMM} enemy")
        active = battle_pet_aliases(SimpleNamespace(embeds=[embed]))
        self.assertEqual(active, ("gspider", "gfish"))
        rosters = {"active": ("gfish", "gspider"), "secondary": ("gfish", "laviniamm")}
        for outcome, xp in (("win", 200), ("tie", 100), ("loss", 50)):
            self.assertEqual(
                battle_pet_xp(xp, outcome, active, rosters),
                {"gspider": xp, "gfish": xp, "laviniamm": xp // 2},
            )
        result = parse_battle_result("You won in 2 turns! | +200 + 1,234 xp | Streak: 500")
        self.assertEqual(result.xp, 1434)
        self.assertEqual(battle_pet_xp(result.xp, result.outcome, active, rosters)["laviniamm"], 100)
        self.assertEqual(battle_pet_xp(200, "win", ("gspider",), rosters), {"gspider": 200})
        self.assertEqual(battle_pet_xp(200, "win", (), rosters), {})
        embed.set_field_at(0, name="Custom team", value=f"L. 63 {SPIDER}\nL. 57 unreadable")
        self.assertEqual(battle_pet_aliases(SimpleNamespace(embeds=[embed])), ())

    def test_team_page_roster_keeps_ranked_aliases_and_allows_empty_positions(self):
        snapshot = parse_team_xp_snapshot(
            f"Hassaan's team\nCurrent Streak: 12\n[1] {FISH} My custom nickname\n"
            "Lvl 57 [0/1]\n[2] None\n[3] None"
        )
        self.assertEqual(snapshot.pet_aliases, ("gfish",))

    def test_boss_rewards_give_each_pet_the_full_group_xp(self):
        text = (
            "Rewards Distributed\n"
            "• <:weaponshard:100000000000005> 222\n"
            "• <:crate:100000000000006> 4\n"
            "• <:bcrate:100000000000007> 4\n"
            f"• {SPIDER} {FISH} {LAVINIAMM} +31,175xp\n"
            "• <:deagle:100000000000008> +15,588xp\n"
            "Battle Log\n"
        )
        pets, rewards = boss_rewards(text)
        self.assertEqual(pets["gfish"], 31175)
        self.assertEqual(pets["laviniamm"], 31175)
        self.assertEqual(sum(pets.values()), 109113)
        self.assertEqual(rewards, {"weaponshard": 222, "crate": 4, "bcrate": 4})

    def test_hunt_parser_captures_xp_line_not_caught_animals(self):
        text = f"🌱 | Hassaan, hunt is empowered!\nYou found: {SPIDER}\n{FISH} {LAVINIAMM} gained **11xp**!"
        self.assertEqual(pet_xp(text, HUNT_XP_LINE), {"gfish": 11, "laviniamm": 11})
        self.assertEqual(pet_xp("HUNTBOT brought back 168,000 xp!", HUNT_XP_LINE), {})

    def test_opt_in_dedupe_and_opt_out(self):
        with tempfile.TemporaryDirectory() as directory:
            store = GrindingStore(Path(directory) / "grind.db")
            store.initialize()
            day = "2026-12-04"
            store.record(2, day, "battle", "123", {}, {}, 200)
            self.assertEqual(store.report(day, 2)["battle_xp"], 0)
            store.set_enabled(2, True)
            store.record(2, day, "battle", "123", {}, {}, 200)
            store.record(2, day, "battle", "123", {}, {}, 200)
            store.record(2, day, "boss", "guild:123", {"gfish": 1000}, {"crate": 4}, 0)
            store.set_enabled(2, False)
            store.record(2, day, "battle", "124", {}, {}, 100)
            report = store.report(day, 2)
            self.assertEqual(report, {"pets": {"gfish": 1000}, "rewards": {"crate": 4}, "battle_xp": 200})
            self.assertIn("1,000 pet XP", render_report(day, report).description)

    def test_partial_secondary_team_and_emoji_name_rollup(self):
        text = f"{SPIDER} {FISH} {LAVINIAMM} +20,000xp\n<a:GFISH:100000000000009> +8,000xp"
        self.assertEqual(pet_xp(text), {"gspider": 20000, "gfish": 28000, "laviniamm": 20000})
        with patch("cogs.grinding_report.ui_emoji_text", return_value="<:pet_gfish:100000000000010>") as emoji:
            report = render_report("2026-12-04", {"pets": {"gfish": 28000}, "rewards": {}, "battle_xp": 0}, SimpleNamespace())
        self.assertIn("<:pet_gfish:100000000000010> gfish · **28,000 XP**", report.description)
        self.assertEqual(emoji.call_args.args[1], "pet_fish")

    def test_hunt_identity_fails_closed_for_duplicate_names(self):
        cog = GrindingReports(SimpleNamespace())
        cog.enabled.add(42)
        now = time.monotonic()
        cog.hunts[6] = [(now, 100, 42, ("same name",))]
        self.assertEqual(cog.match_hunt(6, 110, "Same Name"), 42)
        self.assertIsNone(cog.match_hunt(6, 110, "Other Name"))
        cog.hunts[6].append((now, 101, 43, ("same name",)))
        self.assertIsNone(cog.match_hunt(6, 110, "Same Name"))


class BossMenuTests(unittest.IsolatedAsyncioTestCase):
    async def test_battle_queue_persists_per_pet_xp_once_and_uses_saved_rosters(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "grind.db"
            store = GrindingStore(db)
            store.initialize()
            self.assertFalse(store.save_roster(42, "secondary", ("laviniamm",)))
            store.set_enabled(42, True)
            self.assertTrue(store.save_roster(42, "active", ("gfish",)))
            self.assertTrue(store.save_roster(42, "secondary", ("laviniamm",)))
            cog = GrindingReports(SimpleNamespace())
            cog.store = GrindingStore(db)
            cog.enabled = cog.store.initialize()
            embed = discord.Embed()
            embed.add_field(name="Active", value=f"L. 57 {FISH} fish")
            embed.add_field(name="Enemy Team", value=f"L. 12 {SPIDER} spider")
            message = SimpleNamespace(id=1578458527213555753, embeds=[embed])
            worker = asyncio.create_task(cog.record_battles())
            try:
                cog.queue_battle(42, message, 200, "win")
                cog.queue_battle(42, message, 200, "win")
                await asyncio.wait_for(cog.battles.join(), timeout=5)
                self.assertEqual(cog.store.report("2026-12-04", 42), {
                    "pets": {"gfish": 200, "laviniamm": 100}, "rewards": {}, "battle_xp": 0,
                })
            finally:
                worker.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await worker

    def test_top_alias_respects_server_prefix_and_preserves_old_alias(self):
        for command, prefix in (("h top", "h"), ("HTOP", "h"), ("? top", "?"), ("h leaderboard", "h")):
            self.assertTrue(matches_helper_command(command, prefix, PREFIX_BOSS_LEADERBOARD_TRIGGERS))
        self.assertFalse(matches_helper_command("owo top", "h", PREFIX_BOSS_LEADERBOARD_TRIGGERS))

    async def test_separate_menu_and_compact_server_board(self):
        def board_page(board, _cycle, _guild_id, *, page, limit):
            if board != "server":
                return [f"Rank {rank:02}" for rank in range(1, limit + 1)], 0, 1
            return [
                f"Rank {rank:02} [📜](https://example.com)"
                for rank in range(page * limit + 1, min(page * limit + limit, 45) + 1)
            ], page, 3

        tracker = SimpleNamespace(damage_leaderboard_page=AsyncMock(side_effect=board_page))
        cog = SimpleNamespace(bot=SimpleNamespace(
            get_cog=lambda _: tracker, get_guild=lambda _: SimpleNamespace(name="Sleepy OwO Clan"),
        ))
        cog.build_boss_leaderboard = BossGenerator.build_boss_leaderboard.__get__(cog)
        view = BossLeaderboardView(cog, 1, 2, True, "server")
        self.assertEqual(len(view.picker.options), 5)
        embed = await view.render()
        self.assertEqual(embed.title, "Sleepy OwO Clan · Top hitters")
        self.assertEqual(view.page_number.label, "1/3")
        self.assertTrue(view.previous.disabled)
        self.assertFalse(view.next.disabled)
        self.assertIn("Rank 20", embed.description)
        self.assertNotIn("Rank 21", embed.description)
        embed = await view.render(page=2)
        self.assertEqual(view.page_number.label, "3/3")
        self.assertFalse(view.previous.disabled)
        self.assertTrue(view.next.disabled)
        self.assertIn("Rank 45", embed.description)
        self.assertNotIn("Rank 40", embed.description)
        self.assertIn("📜", embed.description)
        self.assertIn("Guild Boss Result Notifications", embed.fields[0].value)
        self.assertIsNone(embed.footer.text)
        for board in ("hit_day", "hit_all"):
            global_board = BossLeaderboardView(cog, 1, 2, True, board)
            global_embed = await global_board.render()
            self.assertIn("Rank 20", global_embed.description)
            self.assertEqual(global_board.children, [global_board.picker])

    async def test_twenty_local_rows_fit_with_a_working_scroll_on_each(self):
        url = "https://owobot.com/battle-log?uuid=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        tracker = SimpleNamespace(damage_leaderboard_page=AsyncMock(return_value=(
            [f"`{rank:>3}` `   123,456` `  3` `{'p' * 32}`" + f" [📜]({url})" * 3
             for rank in range(1, 21)], 0, 1,
        )))
        cog = SimpleNamespace(bot=SimpleNamespace(get_cog=lambda _: tracker, get_guild=lambda _: None))
        embed, _, _ = await BossGenerator.build_boss_leaderboard(cog, 1, "server", True)
        self.assertLessEqual(len(embed.description), 4096)
        rows = embed.description.splitlines()[3:]
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(f"[📜]({url})" in row for row in rows))

    async def test_hit_rows_use_username_not_ticket_nickname_and_keep_links(self):
        uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        member = SimpleNamespace(name="player1", display_name="Player 🎟️")
        guild = SimpleNamespace(get_member=lambda _: member)
        tracker = TicketTracker(SimpleNamespace(get_guild=lambda _: guild))
        tracker.store = SimpleNamespace(run_hit_query=lambda *_: [
            {"user_id": 42, "damage": 123456, "tickets": 2, "logs": uuid, "total_players": 1},
        ])
        rows, _, _ = await tracker.damage_leaderboard_page("server", "2026-12-04", 1)
        self.assertIn("123,456", rows[0])
        self.assertIn("`player1`", rows[0])
        self.assertNotIn("🎟", rows[0])
        self.assertIn(f"[📜](https://owobot.com/battle-log?uuid={uuid})", rows[0])

    async def test_local_sql_pages_through_all_recorded_players(self):
        import uuid
        with tempfile.TemporaryDirectory() as directory:
            store = TicketStore(Path(directory) / "tickets.db")
            await store.initialize()
            cycle = "2026-12-04"
            with store._connect() as db:
                db.executemany(
                    "INSERT INTO boss_hit_records VALUES (?, 1, ?, ?, ?, 0)",
                    [(str(uuid.UUID(int=i)), i, cycle, 50 - i) for i in range(1, 46)],
                )
            tracker = TicketTracker(SimpleNamespace(get_guild=lambda _: None, get_user=lambda _: None))
            tracker.store = store
            rows, page, pages = await tracker.damage_leaderboard_page("server", cycle, 1, page=1)
            self.assertEqual((len(rows), page, pages), (20, 1, 3))
            self.assertTrue(rows[0].startswith("` 21`"))
            rows, page, pages = await tracker.damage_leaderboard_page("server", cycle, 1, page=99)
            self.assertEqual((len(rows), page, pages), (5, 2, 3))
