import asyncio
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import time

import discord

from cogs.boss_generator import BossLeaderboardControl, BossLeaderboardView, BossGenerator, PREFIX_BOSS_LEADERBOARD_TRIGGERS
from cogs.helper_prefix import matches_helper_command
from cogs.grinding_report import (
    GrindingReports, GrindingStore, HUNT_XP_LINE, PACIFIC, battle_pet_aliases, battle_pet_xp, boss_rewards, pet_xp, render_report,
)
from cogs.ticket_tracker import TicketStore, TicketTracker
from cogs.team_templates import extract_all_text
from cogs.xp_tools import ForecastSettings, XPTools, owns_owo_team_card, owo_team_page, parse_battle_result, parse_team_xp_snapshot


SPIDER = "<:gspider:100000000000001>"
FISH = "<:gfish:100000000000002>"
LAVINIAMM = "<a:laviniamm:100000000000003>"


def team_card(page, pet, *, owner=42, count=2):
    return {
        "author": {"id": "408785106942164992"},
        "embeds": [{
            "author": {"name": "A custom OwO team", "icon_url": f"https://cdn.discordapp.com/avatars/{owner}/test.png"},
            "description": "owo team add {animal} {pos}",
            "fields": [
                {"name": f"[1] {pet} Renamed pet", "value": "Lvl 57 [1,200/9,000]"},
                {"name": "[2] None", "value": "No pet"},
                {"name": "[3] None", "value": "No pet"},
            ],
            "footer": {"text": "Current Streak: 20 | Highest Streak: 25" + (" ⭐" if page == 1 else "")},
        }],
        "components": [{"type": 1, "components": [{"type": 2, "label": f"{page}/{count}", "disabled": True}]}],
    }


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

    def test_page_number_and_owner_must_come_from_card_metadata(self):
        raw = team_card(2, FISH)
        self.assertEqual(owo_team_page(raw), (2, 2))
        self.assertTrue(owns_owo_team_card(raw, 42))
        self.assertFalse(owns_owo_team_card(raw, 99))
        raw["interaction_metadata"] = {"user": {"id": "99"}}
        self.assertFalse(owns_owo_team_card(raw, 42))
        raw["components"][0]["components"][0]["disabled"] = False
        self.assertIsNone(owo_team_page(raw))

    def test_edited_team_card_keeps_each_pet_with_its_own_xp_field(self):
        raw = team_card(1, FISH)
        raw["embeds"][0]["fields"] = [
            {"value": f"Lvl {level} [{level * 100:,}/10,000]", "name": f"[{index}] {emoji} pet"}
            for index, (level, emoji) in enumerate(((54, FISH), (43, SPIDER), (57, LAVINIAMM)), 1)
        ]
        snap = parse_team_xp_snapshot(extract_all_text(raw))
        self.assertEqual([(pet.position, pet.level, pet.current_xp) for pet in snap.pets],
                         [(1, 54, 5400), (2, 43, 4300), (3, 57, 5700)])
        self.assertEqual([p[:2] for p in snap.roster_xp], [("gfish", 54), ("gspider", 43), ("laviniamm", 57)])

    def test_numbered_rosters_follow_the_battling_team_and_skip_unverified_reserves(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "grind.db"
            store = GrindingStore(db)
            store.initialize()
            a, b, c = (((name, 57, 100, 1000),) for name in ("gfish", "gspider", "laviniamm"))
            self.assertEqual(store.save_team_page(42, 1, 2, 100, a), set())
            store.set_enabled(42, True)
            self.assertEqual(store.save_team_page(42, 1, 2, 100, a), {1})
            self.assertEqual(store.battle_rosters(42, ("gfish",)), {})
            self.assertEqual(store.save_team_page(42, 2, 2, 100, b), {1, 2})
            self.assertEqual(GrindingStore(db).battle_rosters(42, ("gspider",)), {
                "active": ("gspider",), "secondary": ("gfish",),
            })
            self.assertEqual(store.battle_rosters(43, ("gspider",)), {})
            self.assertEqual(store.save_team_page(42, 3, 3, 101, c), {3})
            self.assertEqual(store.save_team_page(42, 1, 2, 100, a), set())
            self.assertEqual(store.battle_rosters(42, ("laviniamm",)), {})
            store.save_team_page(42, 1, 3, 101, a)
            store.save_team_page(42, 2, 3, 101, b)
            self.assertEqual(store.battle_rosters(42, ("gspider",))["secondary"], ("laviniamm",))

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
    async def test_final_card_recovers_null_damage_without_touching_tickets(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TicketStore(Path(directory) / "boss.db")
            await store.initialize()
            now = int(datetime(2026, 12, 4, 12, tzinfo=PACIFIC).timestamp())
            owner, uuid = 123456789012345, "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
            card = ("## Guild Boss Defeated!\nTop 10 Damage Dealt\n"
                    f"**`1`** `69,081` <@{owner}> [📜](https://owobot.com/battle-log?uuid={uuid})\nRewards")
            with store._connect() as db:
                db.execute("INSERT INTO ticket_battle_events VALUES (1, 2, ?, ?, ?, 1)", (owner, uuid, now - 60))
                db.execute("INSERT INTO boss_hit_records VALUES (?, 1, ?, NULL, NULL, ?)", (uuid, owner, now))
            self.assertEqual(store.save_final_boss_card_scores(2, 3, card, now), 0)
            self.assertEqual(store.save_final_boss_card_scores(1, 3, card, now), 1)
            self.assertEqual(store.save_final_boss_card_scores(1, 3, card, now), 0)
            api = SimpleNamespace(fetch_battle_log_hp=AsyncMock(return_value=None))
            tracker = TicketTracker(SimpleNamespace(get_cog=lambda _: api))
            tracker.store = store
            with patch("cogs.ticket_tracker.time.time", return_value=now):
                await tracker.import_boss_hits()
                await tracker.import_boss_hits()
            self.assertEqual(tuple(store.run_hit_query("SELECT damage, cycle FROM boss_hit_records")[0]),
                             (69081, "2026-12-04"))
            self.assertEqual(store.run_hit_query("SELECT applied FROM ticket_battle_events")[0][0], 1)
            api.fetch_battle_log_hp.assert_awaited_once_with(uuid)

    async def test_public_hit_is_recovered_without_enabling_ticket_tracking_or_private_mail(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TicketStore(Path(directory) / "boss.db")
            await store.initialize()
            now = int(time.time())
            public = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
            mail = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
            with store._connect() as db:
                db.execute("INSERT INTO ticket_tracking_preferences VALUES (1, 42, 0, ?)", (now,))
                db.execute("INSERT INTO ticket_battle_events VALUES (1, 2, 42, ?, ?, 0)", (public, now - 2000))
                db.execute("INSERT INTO boss_hit_records VALUES (?, 1, 42, NULL, 0, ?)", (public, now - 1900))
                db.execute("INSERT INTO boss_mail_hit_links VALUES (?, 1, 42, ?)", (mail, now - 100))
            fetch = AsyncMock(return_value=SimpleNamespace(timestamp_ms=(now - 2001) * 1000,
                                                          initial_hp=(900, 900, 900), final_hp=(0, 0, 100)))
            tracker = TicketTracker(SimpleNamespace(get_cog=lambda _: SimpleNamespace(fetch_battle_log_hp=fetch)))
            tracker.store = store
            tracker.tracking_opt_outs = {1: {42}}
            await tracker.import_boss_hits()
            fetch.assert_awaited_once_with(public)
            values = {row["battle_uuid"]: row["damage"] for row in store.run_hit_query(
                "SELECT battle_uuid, damage FROM boss_hit_records"
            )}
            self.assertEqual(values, {public: 2600, mail: 0})
            self.assertEqual(store.run_hit_query("SELECT enabled FROM ticket_tracking_preferences")[0][0], 0)
            self.assertEqual(store.run_hit_query("SELECT applied FROM ticket_battle_events")[0][0], 0)

    async def test_leaderboard_control_can_recover_without_original_view(self):
        response = SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock())

        async def render(guild_id, board, today, *, page):
            response.defer.assert_awaited_once()
            self.assertEqual((guild_id, board, today, page), (1, "server", True, 2))
            return discord.Embed(title="Recovered"), 2, 3

        cog = SimpleNamespace(build_boss_leaderboard=AsyncMock(side_effect=render))
        interaction = SimpleNamespace(user=SimpleNamespace(id=42), guild_id=1, response=response,
                                      client=SimpleNamespace(get_cog=lambda _: cog), edit_original_response=AsyncMock())
        button = discord.ui.Button(custom_id="bossboard:v1:42:1:server:1:next")
        match = BossLeaderboardControl.__discord_ui_compiled_template__.fullmatch(button.custom_id)
        control = await BossLeaderboardControl.from_custom_id(interaction, button, match)
        await control.callback(interaction)
        self.assertEqual(interaction.edit_original_response.await_args.kwargs["view"].page_number.label, "3/3")

    async def test_grinding_tip_goes_in_the_regular_dm_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            user = SimpleNamespace(send=AsyncMock())
            cog = GrindingReports(SimpleNamespace(get_user=lambda _: user))
            cog.store = GrindingStore(Path(directory) / "grind.db")
            cog.store.initialize()
            cog.store.set_enabled(42, True)
            cog.enabled.add(42)
            cog.store.record(42, "2026-12-04", "battle", "first", {"gfish": 200}, {}, 0)
            cog.store.record(42, "2026-12-05", "battle", "second", {"gfish": 200}, {}, 0)
            with patch("cogs.grinding_report.datetime") as clock, patch(
                "cogs.grinding_report.asyncio.sleep", AsyncMock(),
            ):
                clock.now.return_value = datetime(2026, 12, 5, tzinfo=PACIFIC)
                await cog.deliver_daily()
                clock.now.return_value = datetime(2026, 12, 6, tzinfo=PACIFIC)
                await cog.deliver_daily()
            first, second = [call.kwargs["embed"] for call in user.send.await_args_list]
            self.assertTrue(any("Click the helper’s 💾" in field.value for field in first.fields))
            self.assertFalse(any("Click the helper’s 💾" in field.value for field in second.fields))

    async def test_floppy_saves_first_page_and_raw_edit_updates_the_same_panel(self):
        analytics = SimpleNamespace(enabled={42, 99}, capture_team_page=AsyncMock(side_effect=({1}, {1, 2})))
        cog = XPTools(SimpleNamespace(get_cog=lambda name: analytics if name == "GrindingReports" else None))
        cog.store = SimpleNamespace(get_forecast_settings=AsyncMock(return_value=ForecastSettings()))
        panel = SimpleNamespace(edit=AsyncMock())
        channel = SimpleNamespace(send=AsyncMock(return_value=panel))
        reaction = SimpleNamespace(user_id=42, guild_id=1, channel_id=5, message_id=125)
        with patch("cogs.xp_tools.get_guild_helper_prefix", AsyncMock(return_value="h")):
            await cog.send_team_tools_from_reaction(reaction, team_card(1, FISH), channel)
            await cog.send_team_tools_from_reaction(
                SimpleNamespace(user_id=99, guild_id=1, channel_id=5, message_id=126), team_card(1, FISH), channel,
            )
        analytics.capture_team_page.assert_awaited_once_with(42, 1, 2, 125, (("gfish", 57, 1200, 9000),))
        original = channel.send.await_args_list[0].kwargs
        self.assertIn("Team 1/2", original["embed"].title)
        self.assertIn("Active in OwO", original["embed"].fields[-1].value)
        edit = SimpleNamespace(message_id=125, channel_id=5, data=team_card(2, SPIDER))
        await cog.on_raw_message_edit(edit)
        await cog.on_raw_message_edit(edit)
        self.assertEqual(analytics.capture_team_page.await_count, 2)
        analytics.capture_team_page.assert_awaited_with(42, 2, 2, 125, (("gspider", 57, 1200, 9000),))
        panel.edit.assert_awaited_once()
        self.assertIn("Team 2/2", panel.edit.await_args.kwargs["embed"].title)
        self.assertNotIn("Active in OwO", panel.edit.await_args.kwargs["embed"].fields[-1].value)
        self.assertEqual(original["view"].snapshot.pet_aliases, ("gspider",))
        self.assertNotIn(126, cog.team_page_watches)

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
        self.assertEqual(len(view.picker.options), 6)
        self.assertIn("server_all", [option.value for option in view.picker.options])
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
            self.assertEqual([item.item for item in global_board.children], [global_board.picker])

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
