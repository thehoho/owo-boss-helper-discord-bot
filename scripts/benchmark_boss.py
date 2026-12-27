"""Offline replay: python scripts/benchmark_boss.py. No Discord or production data."""
import asyncio
import gc
import os
import math
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
import time
from types import SimpleNamespace as NS

ROOT = Path(os.environ.get("BOSS_REPLAY_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT))
from cogs import boss_generator as bg, helper_prefix as helper, owo_prefix as owo

clock = time.perf_counter


async def replay(size, directory):
    samples = {key: [] for key in ("command", "chat", "lag", "download", "image", "blueprint", "save")}
    images = [p.read_bytes() for p in sorted((ROOT / "tests/fixtures").glob("boss_hp*.png"))]
    guilds = range(1, size + 1)
    helper._PREFIX_CACHE.update(dict.fromkeys(guilds, "h"))
    owo.DATABASE_FILE = directory / f"{size}.db"
    bg.COOLDOWN_CONFIG_FILE = directory / "config.json"
    with sqlite3.connect(owo.DATABASE_FILE) as db:
        db.execute("CREATE TABLE team_guild_config(guild_id INTEGER PRIMARY KEY, owo_prefix TEXT)")
        db.executemany("INSERT INTO team_guild_config VALUES (?, 'w')", [(g,) for g in guilds])
    db.close()
    cog = bg.BossGenerator(NS())
    cog.cooldown_config = {str(g): {"channel_id": g, "last_result": "ready",
                                    "active_boss_message_ids": list(range(20))} for g in guilds}
    calls = 0
    connect = owo._connect

    def counted():
        nonlocal calls
        calls += 1
        return connect()

    owo._connect = counted

    class Download:
        closed = False
        status = 200

        def get(self, url, **kwargs):
            return Download.with_index(int(url.rsplit("/", 1)[1]))

        @classmethod
        def with_index(cls, i):
            obj = cls()
            obj.index = i
            return obj

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        @property
        def content(self):
            return self

        async def iter_chunked(self, size):
            yield await self.read()

        async def read(self):
            start = clock()
            await asyncio.sleep(.005)
            samples["download"].append(clock() - start)
            return images[self.index]

    cog.http_session = Download()
    # Cold OCR measured separately from interleaved queue/network/cache timings.
    cold = []
    for body in images * 3:
        start = clock()
        assert bg.read_hp_from_image_bytes(body, cog.hp_templates)[0]
        cold.append(clock() - start)
    samples["ocr_uncached"] = cold

    async def command(g, started):
        msg = NS(guild=NS(id=g), channel=NS(id=g), author=NS(bot=False, id=g),
                 content="w boss i" if g % 4 == 0 else "hello everyone")
        await cog.on_message(msg)
        if g % 4 == 0:
            assert bg.active_sessions.pop(g, None)
        samples["command" if g % 4 == 0 else "chat"].append(clock() - started)

    async def blueprint(g):
        start = clock()
        hp = []
        for i in range(3):
            then = clock()
            data = {"attachments": [{"url": f"https://fixture.invalid/{(g+i)%len(images)}"}]}
            value, _ = await cog.detect_hp_from_raw(data)
            assert value
            hp.append(f"{value[0]}/{value[1]}" if isinstance(value, tuple) else value)
            samples["image"].append(clock() - then)
        bg.build_command([{"exact": True, "part": "30 pig"}] * 3, hp)
        samples["blueprint"].append(clock() - start)

    async def beat():
        while True:
            then = clock()
            await asyncio.sleep(.005)
            samples["lag"].append(max(0, clock() - then - .005))

    timer = asyncio.create_task(beat())
    start, cpu = clock(), time.process_time()
    for n in range(0, size, 40):
        tasks = [command(g, clock()) for g in range(n+1, n+41)]
        await asyncio.gather(*tasks, *(blueprint(g) for g in range(n, n+4)))
        then = clock()
        if hasattr(cog, "persist_config"):
            await cog.persist_config()
        else:
            bg.save_cooldown_config(cog.cooldown_config)
        samples["save"].append(clock() - then)
    await asyncio.sleep(.01)
    timer.cancel()
    if sys.platform == "win32":
        import ctypes
        class Counters(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                        ("peak", ctypes.c_size_t), ("rss", ctypes.c_size_t),
                        ("padding", ctypes.c_size_t * 6)]
        stats = Counters()
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(stats), ctypes.sizeof(stats)):
            print("RSS/peak MiB", round(stats.rss / 2**20, 1), round(stats.peak / 2**20, 1))
    owo._connect = connect
    gc.collect()  # legacy connections are not closed explicitly on the baseline
    print(size, "guilds", "seconds", round(clock()-start, 3), "cpu", round(time.process_time()-cpu, 3),
          "sqlite", calls, "image GETs", len(samples["download"]), flush=True)
    for key, values in samples.items():
        print(key, len(values), *(round(x*1000, 2) for x in (
            statistics.median(values), sorted(values)[math.ceil(.95*len(values))-1])), flush=True)


async def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        for size in (320, 1000):
            await replay(size, Path(name))


if __name__ == "__main__":
    asyncio.run(main())
