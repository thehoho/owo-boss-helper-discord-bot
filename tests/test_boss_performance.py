import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cogs import boss_generator as bg, owo_prefix as owo
from cogs.boss_media import BossMedia


class PerformanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_prefix_coalesces_and_invalidates(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(owo, "DATABASE_FILE", Path(tmp)/"test.db"), \
             patch.object(owo, "get_guild_owo_prefix_sync", side_effect=["!", "?"]) as read:
            self.assertEqual(await asyncio.gather(*(owo.get_guild_owo_prefix(7) for _ in range(30))), ["!"]*30)
            self.assertEqual(await owo.get_guild_owo_prefix(7), "!")
            owo.invalidate_owo_prefix(7)
            self.assertEqual(await owo.get_guild_owo_prefix(7), "?")
            self.assertEqual(read.call_count, 2)

    async def test_media_content_change_and_concurrent_download(self):
        class Response:
            status = 200
            body = b"first"

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def read(self):
                await asyncio.sleep(0)
                return self.body

        response = Response()
        session = SimpleNamespace(get=Mock(return_value=response))
        media = BossMedia()
        recognize = Mock(side_effect=[("10", 1), ("0", 1)])

        async def read():
            return await media.read(session, "url", {}, recognize)

        self.assertEqual(await asyncio.gather(*(read() for _ in range(10))), [("10", 1)]*10)
        session.get.assert_called_once()
        self.assertEqual(await read(), ("10", 1))
        response.body = b"next"
        self.assertEqual(await read(), ("0", 1))
        self.assertEqual(recognize.call_count, 2)
        self.assertFalse(media.jobs)

    async def test_writes_coalesce_and_snapshot(self):
        cog = bg.BossGenerator.__new__(bg.BossGenerator)
        cog.cooldown_config = {"1": {"value": [1]}}
        with patch.object(bg, "save_cooldown_config") as save:
            await asyncio.gather(*(cog.persist_config() for _ in range(20)))
            save.assert_called_once()
            cog.cooldown_config["1"]["value"].append(2)
            await cog.persist_config()
            self.assertEqual(save.call_args_list[0].args[0]["1"]["value"], [1])
            self.assertEqual(save.call_args_list[1].args[0]["1"]["value"], [1, 2])
