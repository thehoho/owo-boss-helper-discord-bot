import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from cogs.boss_generator import BossGenerator
from cogs.neon_weapons import NeonWeapons
from cogs.ticket_tracker import TicketTracker, boss_mail_logs, extract_final_single_ticket_scores
from cogs.xp_tools import BattleResult, PendingBattle, XPTools, parse_battle_result


class BattleIdentityTests(unittest.TestCase):
    def setUp(self):
        self.cog = XPTools(NS())
        self.request = PendingBattle(1, 2, 123, 10, ("zed.",), time.monotonic())
        self.cog.pending_by_channel[2] = [self.request]
        self.message = NS(id=20, guild=NS(id=1), channel=NS(id=2), reference=None)

    def test_other_player_is_not_matched_to_only_pending_request(self):
        self.assertIsNone(self.cog.match_pending(self.message, "Another player goes into battle!\nZed."))
        self.assertIs(self.cog.match_pending(self.message, "Zed. goes into battle!"), self.request)
        self.message.reference = NS(message_id=11)
        self.assertIsNone(self.cog.match_pending(self.message, "Zed. goes into battle!"))

    def test_duplicate_names_fail_closed_and_exact_reply_resolves(self):
        self.cog.pending_by_channel[2].append(
            PendingBattle(1, 2, 124, 11, ("zed.",), time.monotonic())
        )
        self.assertIsNone(self.cog.match_pending(self.message, "Zed. goes into battle!"))
        self.message.reference = NS(message_id=10)
        self.assertIs(self.cog.match_pending(self.message, ""), self.request)

    def test_streak_comes_from_the_result_footer(self):
        result = parse_battle_result("Streak: 110\nYou won in 2 turns! | +200 xp | Streak: 109")
        self.assertEqual((result.outcome, result.streak), ("win", 109))


class BossStandingsTests(unittest.TestCase):
    def test_rank_works_during_reset_and_does_not_list_zero_wins(self):
        cycle = "2026-12-04"
        bot = NS(guilds=[NS(id=i) for i in (1, 2, 3, 4)])
        cog = NS(bot=bot, latest_boss_report=BossGenerator.latest_boss_report, cooldown_config={
            "1": {"boss_report_latest": {"cycle": cycle, "defeated": 2}, "owo_lifetime_defeated": 4134},
            "2": {"boss_report_cycle": cycle, "boss_report_defeated": 2},
            "3": {"boss_report_cycle": cycle, "boss_report_defeated": 0},
            "4": {"boss_win_history": {cycle: 1}},
        })
        standings = BossGenerator.boss_win_standings(cog, cycle)
        self.assertEqual([(rank, wins, guild.id, total) for rank, wins, guild, total in standings],
                         [(1, 2, 1, 4134), (1, 2, 2, 0), (3, 1, 4, 0)])


class BossDamageImportTests(unittest.IsolatedAsyncioTestCase):
    async def test_mailbox_edit_keeps_original_owner_without_interaction_metadata(self):
        tracker = TicketTracker(NS())
        owner = 123456789012345678
        tracker.capture_boss_mail = AsyncMock()
        tracker.observe_mailbox(2, 3, f"## 📫 <@{owner}>'s Mailbox")
        await tracker.on_raw_message_edit(NS(
            guild_id=1, channel_id=2, message_id=3,
            data={"content": "You defeated a guild boss!"},
        ))
        tracker.capture_boss_mail.assert_awaited_once_with(1, "You defeated a guild boss!", owner)

    async def test_late_milestone_result_does_not_prompt_after_next_command(self):
        cog = XPTools(NS())
        now = time.monotonic()
        cog.pending_by_channel[2] = [
            PendingBattle(1, 2, 123, 10, ("zed.",), now),
            PendingBattle(1, 2, 123, 30, ("zed.",), now),
        ]
        cog.store = NS(
            get=AsyncMock(return_value=NS(
                enabled=True, last_battle_message_id=0, awaiting_restore=False, mention=False, interval=10,
            )),
            upsert=AsyncMock(),
        )
        channel = NS(id=2, send=AsyncMock())
        message = NS(id=20, guild=NS(id=1), channel=channel, reference=NS(message_id=10))
        with patch("cogs.xp_tools.get_guild_owo_prefix", AsyncMock(return_value="w")):
            await cog.process_battle_result(message, BattleResult("win", 109, 200), "")
        channel.send.assert_not_awaited()
        self.assertEqual(cog.store.upsert.await_args.kwargs["last_streak"], 109)
        self.assertEqual(cog.pending_by_channel[2][0].command_message_id, 30)

    async def test_uses_log_timestamp_and_net_hp_delta(self):
        hit_at = int(datetime(2026, 12, 4, 8, tzinfo=timezone.utc).timestamp())
        uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        log = NS(timestamp_ms=hit_at * 1000, initial_hp=(500, 500, 500), final_hp=(100, 0, 300))
        api = NS(fetch_battle_log_hp=AsyncMock(return_value=log))
        tracker = TicketTracker(NS(get_cog=Mock(return_value=api)))
        tracker.store = NS(run_hit_query=Mock(side_effect=[
            [{"battle_uuid": uuid, "guild_id": 1, "user_id": 2, "detected_at": hit_at + 60, "public_hit": 1,
              "card_damage": 9900, "card_cycle": "2026-12-04"}], [],
        ]))
        await tracker.import_boss_hits()
        self.assertEqual(tracker.store.run_hit_query.call_args.args[1][:5],
                         (uuid, 1, 2, "2026-12-04", 1100))

    def test_only_unambiguous_final_card_rows_are_fallback_evidence(self):
        a, b, c = (f"{x*8}-{x*4}-{x*4}-{x*4}-{x*12}" for x in "abc")
        log = lambda uuid: f"[`📜`](https://owobot.com/battle-log?uuid={uuid})"
        card = ("## <:yay:123456789012345> Guild Boss Defeated!\n### Top 10 Damage Dealt\n"
                f"**`1   `** ` 69,081` <@123456789012345> {log(a)}\n"
                f"**`2   `** ` 58,871` <@123456789012346> {log(b)} {log(c)}\nRewards")
        self.assertEqual(extract_final_single_ticket_scores(card), {a: (123456789012345, 69081)})
        self.assertEqual(extract_final_single_ticket_scores(card.replace("Guild Boss Defeated!", "A Guild Boss Appeared!")), {})

    def test_mail_deduplicates_multiple_logs_and_requires_exact_clan(self):
        uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        card = (
            "## You defeated a guild boss!\n"
            "You and 18 other users defeated the guild boss in **Example Clan**!\n"
            "You dealt `53,605` damage and were ranked 2nd in the damage leaderboard.\n"
            f"https://owobot.com/battle-log?uuid={uuid}"
        )
        self.assertEqual(boss_mail_logs(card, "Example Clan"), (uuid,))
        self.assertEqual(boss_mail_logs(card, "Other Clan"), ())
        second = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        self.assertEqual(boss_mail_logs(card + f"\nhttps://owobot.com/battle-log?uuid={second}\n"
                                       f"https://owobot.com/battle-log?uuid={uuid}", "Example Clan"),
                         (uuid, second))

    async def test_hw_guide_is_plain_text_with_copyable_commands(self):
        with (
            patch("cogs.neon_weapons.get_guild_helper_prefix", AsyncMock(return_value="h")),
            patch("cogs.neon_weapons.get_guild_owo_prefix", AsyncMock(return_value="w")),
            patch("cogs.neon_weapons.ui_emoji_text", return_value="🧮"),
            patch("cogs.neon_weapons.safe_reply", AsyncMock()) as reply,
        ):
            await NeonWeapons.send_guide(NS(bot=NS()), NS(guild=NS(id=1)))
        guide = reply.await_args.args[1]
        self.assertIn("`nw inv public`", guide)
        self.assertIn("**OwO message**, not Neon's", guide)
        self.assertIn("Pencilvester", guide)
        self.assertNotIn("embed", reply.await_args.kwargs)
