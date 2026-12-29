import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import discord

from cogs import boss_generator as bg
from cogs.ticket_tracker import TicketStore, TicketTracker


def message_id(seconds):
    return discord.utils.time_snowflake(datetime.fromtimestamp(seconds, timezone.utc))


class DefeatClockTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cog = bg.BossGenerator.__new__(bg.BossGenerator)
        self.config = {"channel_id": 1, "boss_report_cycle": "2026-12-29", "boss_report_defeated": 0}
        self.cog.cooldown_config = {"1": self.config}
        self.cog.persist_config = AsyncMock()
        self.cog.bot = NS(get_cog=lambda _: None)
        original = bg.current_boss_report_cycle
        self.enterContext(patch.object(bg, "current_boss_report_cycle",
                                     side_effect=lambda now=None: original(now) if now else "2026-12-29"))

    async def test_two_old_cards_with_higher_ids_cannot_undo_nine_wins(self):
        # Result cards were created before other copies that OwO edited much later.
        delays = {1798540006: (13, 589), 1798544582: (75, 530)}
        for kill in (1798531515, 1798538038, 1798539293, 1798540006, 1798542586,
                     1798543933, 1798544582, 1798546573, 1798553075):
            await self.cog.record_boss_report_outcome(1, "defeated", kill)
            if kill not in delays:
                continue
            age, delay = delays[kill]
            expiry = kill + 1800
            self.config.update(last_result="ready", last_boss_key=expiry, last_outcome_event_time=kill,
                               last_source_message_id=message_id(kill - age - 30))
            data = {"content": "A Guild Boss Appeared! Top 10 Damage Dealt "
                               f"runs away <t:{expiry}:R> 15 fighters 1,745 defeated"}
            with patch("cogs.boss_generator.time.time", return_value=kill + delay):
                await self.cog.track_latest_guild_boss_message(1, 2, message_id(kill - age), data)
                self.assertFalse(bg.should_reactivate_completed_boss(self.config, data, message_id(kill)))
                self.assertTrue(bg.should_reactivate_completed_boss(self.config, data, message_id(kill + 1)))
            self.assertEqual(self.config["last_result"], "ready")
        self.assertEqual(self.config["boss_report_defeated"], 9)

    async def test_midnight_uses_outcome_not_spawn_or_processing_time(self):
        reset = bg.boss_report_cycle_bounds("2026-12-29")[0]
        self.config.update(active_boss_first_seen_at=reset - 600, boss_report_cycle="2026-12-28",
                           boss_report_defeated=4)
        await self.cog.record_boss_report_outcome(1, "defeated", reset)
        await self.cog.record_boss_report_outcome(1, "defeated", reset - 1)
        self.assertEqual(self.config["boss_report_defeated"], 1)
        self.assertEqual(self.config["boss_report_latest"]["defeated"], 5)
        self.assertEqual(self.config["boss_win_history"]["2026-12-28"], 5)

    async def test_midnight_report_cannot_reset_a_new_win_while_sending(self):
        reset = bg.boss_report_cycle_bounds("2026-12-29")[0]
        self.config.update(boss_report_channel_id=10, boss_report_cycle="2026-12-28",
                           boss_report_defeated=4)

        async def send(guild_id, cycle, defeated, escaped):
            self.assertEqual((cycle, defeated), ("2026-12-28", 5))
            await self.cog.record_boss_report_outcome(guild_id, "defeated", reset + 1)
            return True

        self.cog.send_boss_daily_report = send
        await self.cog.record_boss_report_outcome(1, "defeated", reset - 1)
        self.assertEqual(self.config["boss_report_defeated"], 1)
        self.assertEqual(self.config["boss_win_history"]["2026-12-28"], 5)


class BestHitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.store = TicketStore(Path(directory) / "test.db")
        await self.store.initialize()
        guilds = {i: NS(id=i, name="Test Server " + str(i), get_member=lambda _: None) for i in (1, 2)}
        self.bot = NS(guilds=list(guilds.values()), get_guild=guilds.get, get_user=lambda _: None,
                      fetch_user=AsyncMock(side_effect=lambda uid: NS(name=f"player{uid}")))
        self.tracker = TicketTracker(self.bot)
        self.tracker.store = self.store
        self.bot.get_cog = lambda _: self.tracker
        self.cog = bg.BossGenerator.__new__(bg.BossGenerator)
        self.cog.bot = self.bot

    def seed(self, records):
        with self.store._connect() as db:
            db.executemany("INSERT INTO boss_hit_records VALUES (?,?,?,?,?,0)", [
                (str(uuid.UUID(int=i)), *row) for i, row in enumerate(records, 1)
            ])

    async def test_local_personal_best_vs_global_individual_tickets(self):
        self.seed([(1, 3, "2026-01-01", 400), (1, 3, "2026-12-29", 300),
                   (2, 4, "2026-12-29", 500), (1, 5, "2026-12-29", 350),
                   (1, 6, None, 0), (1, 7, None, None)])
        view = bg.BossLeaderboardView(self.cog, 1, 1, False, "server_all")
        local = await view.render()
        self.assertIn("All time", local.description)
        self.assertEqual(local.description.count("📜"), 2)
        self.assertIn("400", local.description)
        self.assertNotIn("700", local.description)
        self.assertIn(str(uuid.UUID(int=1)), local.description)
        self.assertNotIn(str(uuid.UUID(int=2)), local.description)
        self.assertNotIn("player4", local.description)
        self.assertTrue(view.children[0].template.fullmatch(view.picker.custom_id))
        global_hits, _, _ = await self.cog.build_boss_leaderboard(1, "hit_all", True)
        self.assertEqual(global_hits.description.count("📜"), 4)
        self.assertIn("Test Server 2 · `player4` [📜]", global_hits.description)
        self.bot.fetch_user.reset_mock()
        self.tracker = TicketTracker(self.bot)
        self.tracker.store = self.store
        self.assertEqual((await view.render()).description, local.description)
        self.bot.fetch_user.assert_not_awaited()

    async def test_pagination_and_long_names(self):
        self.seed([(1, i, "2026-12-01", 1000000 + i) for i in range(1, 24)])
        self.bot.get_guild(1).name = "🌙" * 100
        self.bot.get_user = lambda _: NS(name="x" * 32)
        page, index, total = await self.cog.build_boss_leaderboard(1, "server_all", True, page=20)
        self.assertEqual((index, total, page.description.count("📜")), (1, 2, 3))
        board, _, _ = await self.cog.build_boss_leaderboard(1, "hit_all", True)
        self.assertEqual(board.description.count("📜"), 20)
        self.assertLessEqual(len(board.description.encode("utf-16-le")) // 2, 4096)

    async def test_user_lookup_failure_keeps_player_id_and_log(self):
        self.seed([(1, 9, "2026-12-29", 555)])
        self.bot.fetch_user.side_effect = OSError("offline")
        embed, _, _ = await self.cog.build_boss_leaderboard(1, "hit_all", True)
        self.assertIn("User 9", embed.description)
        self.assertIn(str(uuid.UUID(int=1)), embed.description)
