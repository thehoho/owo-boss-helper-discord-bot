"""Bounded single-flight media operations, scoped to one cog/event loop."""
import asyncio
import hashlib
from collections import OrderedDict

import aiohttp


class BossMedia:
    def __init__(self):
        self.jobs = {}
        self.downloads = asyncio.Semaphore(8)
        self.cpu = asyncio.Semaphore(2)
        self.results = OrderedDict()

    async def once(self, key, operation):
        if key not in self.jobs:
            if len(self.jobs) >= 128:
                raise asyncio.TimeoutError("Boss media queue full")

            async def run():
                try:
                    return await operation()
                finally:
                    self.jobs.pop(key, None)

            task = asyncio.create_task(run())
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            self.jobs[key] = task
        return await asyncio.shield(self.jobs[key])

    async def read(self, session, url, templates, recognize):
        async def download():
            async with self.downloads:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if response.status != 200:
                        return None
                    if getattr(response, "content_length", None) and response.content_length > 8_388_608:
                        return None
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        body.extend(chunk)
                        if len(body) > 8_388_608:
                            return None
                    return bytes(body)

        body = await self.once(("url", url), download)
        if not body:
            return None, 0.0
        key = hashlib.sha256(body).digest()
        if key in self.results:
            self.results.move_to_end(key)
            return self.results[key]

        async def compute():
            async with self.cpu:
                result = await asyncio.to_thread(recognize, body, templates)
                self.results[key] = result
                if len(self.results) > 256:
                    self.results.popitem(last=False)
                return result

        return await self.once(("ocr", key), compute)
