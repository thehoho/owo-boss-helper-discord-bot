import unittest
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from cogs import boss_generator as bg


class PairTests(unittest.IsolatedAsyncioTestCase):
    async def test_log_must_be_newer_and_keep_original_maxima(self):
        now = int(time.time())
        expiry = now + 1200
        cog = bg.BossGenerator(NS())
        cog.upsert_generated_boss_reply = AsyncMock()
        cog.persist_config = AsyncMock()
        state = dict(generated_boss_command="neon b myself vs a, b, c -hp 100 200 300 -m",
                     generated_boss_hp=[100, 200, 300], generated_boss_max_hp=[150, 250, 350],
                     generated_boss_bound_expiry=expiry, generated_boss_created_at=now,
                     generated_boss_capture_ms=now*1000)
        cog.cooldown_config = {"1": state}
        uuid = "483ee741-5dbf-4aa8-acdc-a8dd9a4e5914"
        data = {"content": f"A Guild Boss Appeared! Top 10 Damage Dealt runs away <t:{expiry}:R> 4 fighters 5 defeated",
                "components": [{"url": f"https://owobot.com/battle-log?uuid={uuid}"}]}
        for delta, hp, expected in [(-1, (101, 202, 303), [100, 200, 300]),
                                    (1, (0, 120, 211), [0, 120, 211]),
                                    (2, (0, 251, 200), [0, 120, 211])]:
            cog.freshest_battle_log_hp = AsyncMock(return_value=bg.BattleLogHP(
                uuid=uuid, timestamp_ms=now*1000+delta, initial_hp=(150, 250, 350),
                final_hp=hp, enemy_names=("A", "B", "C")))
            await cog.refresh_generated_boss_command_from_logs(1, 2, 3, data)
            self.assertEqual(state["generated_boss_hp"], expected)
            self.assertEqual(state["generated_boss_max_hp"], [150, 250, 350])

    def test_original_images(self):
        templates = bg.load_hp_templates()
        for p in (Path(__file__).parent / "fixtures").glob("boss_hp*.png"):
            hp = p.stem.split("_")[-1]
            self.assertEqual(bg.read_hp_pair(p.read_bytes(), templates)[0], (hp, int(hp)))
        self.assertIsNone(bg.read_hp_pair(b"bad", templates)[0])

    def test_numeric_neon_and_missing_max(self):
        cmd = "neon b myself vs a, b, c -hp 300000 125000 0 -m"
        result = bg.format_blueprint(cmd, [300000, 300000, None])
        self.assertEqual(result.splitlines(), ["1/3  300,000 / 300,000", "2/3  125,000 / 300,000",
                                              "3/3  0 / ?", f"`{cmd}`"])
        self.assertEqual(bg.format_blueprint(cmd), f"`{cmd}`")
        self.assertIn("placeholder", bg.format_blueprint(cmd, [None]*3, [1]))

    async def test_revisits_versions_and_page_order(self):
        session = bg.BossSession(1, 17)
        channel = NS(send=AsyncMock(), guild=NS(id=4), get_partial_message=lambda _: NS(add_reaction=AsyncMock()))
        cog = bg.BossGenerator.__new__(bg.BossGenerator)
        cog.bot = NS(get_channel=lambda _: channel)
        cog.cooldown_config = {}
        cog.persist_config = AsyncMock()
        with patch.dict(bg.active_sessions, {17: session}), patch.object(
            bg, "parse_boss", return_value={"part": "30 pig", "exact": True}
        ):
            for page, pair, score, version in [
                (2, ("120", 220), 1, 2), (2, ("80", 220), 1, 4), (2, ("110", 220), 1, 3),
                (2, ("10", 999), 1, 5), (2, ("11", 220), .1, 6),
                (3, ("0", 330), 1, 7), (1, ("110", 110), 1, 8)
            ]:
                await bg.process_boss_page(cog, 17, 31, "Lvl 30 pig", "info", page, pair, score, version)
        self.assertEqual(cog.cooldown_config["4"]["generated_boss_max_hp"], [110, 220, 330])
        self.assertIn("-hp 110 80 0 -m", channel.send.await_args.args[0])
