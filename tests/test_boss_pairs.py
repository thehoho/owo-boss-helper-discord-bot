import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from cogs import boss_generator as bg


class PairTests(unittest.IsolatedAsyncioTestCase):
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
