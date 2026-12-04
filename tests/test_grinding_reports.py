import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import time

from cogs.boss_generator import BossLeaderboardView, BossGenerator
from cogs.grinding_report import GrindingReports, GrindingStore, HUNT_XP_LINE, boss_rewards, pet_xp, render_report
from cogs.ticket_tracker import TicketTracker


SPIDER = "<:gspider:100000000000001>"
FISH = "<:gfish:100000000000002>"
LAVINIAMM = "<a:laviniamm:100000000000003>"


class GrindingReportsTests(unittest.TestCase):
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
    async def test_separate_menu_and_compact_server_board(self):
        tracker = SimpleNamespace(damage_leaderboard=AsyncMock(return_value=[
            f"Rank {rank:02} [📜](https://example.com)" for rank in range(1, 21)
        ]))
        cog = SimpleNamespace(bot=SimpleNamespace(
            get_cog=lambda _: tracker, get_guild=lambda _: SimpleNamespace(name="Sleepy OwO Clan"),
        ))
        cog.build_boss_leaderboard = BossGenerator.build_boss_leaderboard.__get__(cog)
        view = BossLeaderboardView(cog, 1, 2, True, "server")
        self.assertEqual(len(view.picker.options), 5)
        embed = await view.render()
        self.assertEqual(embed.title, "Sleepy OwO Clan · Top hitters")
        self.assertEqual(view.page_number.label, "1/2")
        self.assertTrue(view.previous.disabled)
        self.assertFalse(view.next.disabled)
        self.assertIn("Rank 10", embed.description)
        self.assertNotIn("Rank 11", embed.description)
        embed = await view.render(page=1)
        self.assertEqual(view.page_number.label, "2/2")
        self.assertFalse(view.previous.disabled)
        self.assertTrue(view.next.disabled)
        self.assertIn("Rank 20", embed.description)
        self.assertNotIn("Rank 10", embed.description)
        self.assertIn("📜", embed.description)
        self.assertIn("Guild Boss Result Notifications", embed.fields[0].value)
        self.assertIsNone(embed.footer.text)
        tracker.damage_leaderboard.assert_awaited_with("server", embed.description.split("**")[1].split(" ")[0], 1, limit=20)

    async def test_hit_rows_use_username_not_ticket_nickname_and_keep_links(self):
        uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        member = SimpleNamespace(name="player1", display_name="Player 🎟️")
        guild = SimpleNamespace(get_member=lambda _: member)
        tracker = TicketTracker(SimpleNamespace(get_guild=lambda _: guild))
        tracker.store = SimpleNamespace(run_hit_query=lambda *_: [
            {"user_id": 42, "damage": 123456, "tickets": 2, "logs": uuid},
        ])
        rows = await tracker.damage_leaderboard("server", "2026-12-04", 1)
        self.assertIn("123,456", rows[0])
        self.assertIn("`player1`", rows[0])
        self.assertNotIn("🎟", rows[0])
        self.assertIn(f"[📜](https://owobot.com/battle-log?uuid={uuid})", rows[0])
