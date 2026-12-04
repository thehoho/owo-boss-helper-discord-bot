"""Opt-in daily XP and boss reward summaries from verified OwO responses."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .team_templates import OWO_BOT_ID, extract_message_text
from .owo_prefix import get_guild_owo_prefix, is_owo_prefixed_command
from .xp_tools import identity_tokens, battle_identity
from .team_guides import animal_emoji_key
from .ui_emojis import ui_emoji_text

PACIFIC = ZoneInfo("America/Los_Angeles")
DATABASE_FILE = Path(__file__).resolve().parent.parent / "grinding_reports.db"
EMOJI = r"<a?:[A-Za-z0-9_]+:\d{15,22}>"
PET_EMOJI_NAME = re.compile(r"<a?:([A-Za-z0-9_]{1,32}):\d{15,22}>")
XP_LINE = re.compile(rf"((?:{EMOJI}[ \t]*)+)\+?[ \t]*[\x60*]*([\d,]+)[ \t]*xp", re.I)
HUNT_XP_LINE = re.compile(rf"((?:{EMOJI}[ \t]*)+)\s*gained\s+[\x60*]*([\d,]+)[ \t]*xp", re.I)
REWARD_LINE = re.compile(r"<a?:(weaponshard|crate|bcrate):\d{15,22}>[ \t]*[\x60*]*([\d,]+)", re.I)
FROM_OWO_HUNT = re.compile(
    r"^\s*(?:<[^>\n]+>|[^\w|\n])*\s*\|\s*([^\n|]+?)"
    r"(?:,\s*(?:hunt\b|you\b)|\s+spent\s+\d)",
    re.I,
)


def pet_xp(text: str, pattern: re.Pattern = XP_LINE) -> dict[str, int]:
    totals: dict[str, int] = {}
    for match in pattern.finditer(text.replace("`", "").replace("*", "")):
        amount = int(match[2].replace(",", ""))
        for name in PET_EMOJI_NAME.findall(match[1]):
            key = name.casefold()
            totals[key] = totals.get(key, 0) + amount
    return totals


def boss_rewards(text: str) -> tuple[dict[str, int], dict[str, int]]:
    parts = re.split(r"(?i)rewards distributed", text, maxsplit=1)
    if len(parts) != 2:
        return {}, {}
    section = re.split(r"(?i)battle log", parts[1], maxsplit=1)[0].replace("`", "").replace("*", "")
    rewards = {kind.lower(): int(amount.replace(",", "")) for kind, amount in REWARD_LINE.findall(section)}
    return pet_xp(section), rewards


class GrindingStore:
    def __init__(self, path: Path):
        self.path = path

    def query(self, sql: str, parameters: tuple = ()) -> list:
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            return db.execute(sql, parameters).fetchall()

    def initialize(self) -> set[int]:
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS grinding_profiles (user_id INTEGER PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS grinding_events (
                    user_id INTEGER, day TEXT, source TEXT, event_id TEXT,
                    pet_xp TEXT, rewards TEXT, battle_xp INTEGER,
                    PRIMARY KEY(user_id, source, event_id)
                );
                CREATE INDEX IF NOT EXISTS grinding_day ON grinding_events(day, user_id);
                CREATE TABLE IF NOT EXISTS grinding_deliveries (
                    day TEXT, user_id INTEGER, PRIMARY KEY(day, user_id)
                );
            """)
            return {row[0] for row in db.execute("SELECT user_id FROM grinding_profiles")}

    def set_enabled(self, user_id: int, enabled: bool) -> None:
        self.query(
            "INSERT OR IGNORE INTO grinding_profiles VALUES (?)" if enabled else
            "DELETE FROM grinding_profiles WHERE user_id=?",
            (user_id,),
        )

    def record(self, user_id: int, day: str, source: str, event_id: str,
               pets: dict[str, int], rewards: dict[str, int], battle_xp: int) -> None:
        self.query(
            """INSERT OR IGNORE INTO grinding_events
               SELECT ?, ?, ?, ?, ?, ?, ? WHERE EXISTS
               (SELECT 1 FROM grinding_profiles WHERE user_id=?)""",
            (user_id, day, source, event_id, json.dumps(pets), json.dumps(rewards), battle_xp, user_id),
        )

    def report(self, day: str, user_id: int) -> dict:
        rows = self.query(
            "SELECT pet_xp, rewards, battle_xp FROM grinding_events WHERE day=? AND user_id=?",
            (day, user_id),
        )
        pets: dict[str, int] = {}
        rewards: dict[str, int] = {}
        for pet_json, reward_json, _ in rows:
            for result, data in ((pets, pet_json), (rewards, reward_json)):
                for key, amount in json.loads(data).items():
                    result[key] = result.get(key, 0) + amount
        return {"pets": pets, "rewards": rewards, "battle_xp": sum(row[2] for row in rows)}


def render_report(day: str, report: dict, bot: commands.Bot | None = None) -> discord.Embed:
    embed = discord.Embed(title=f"Daily grinding report · {day}", color=0x5865F2)
    pets = sorted(report["pets"].items(), key=lambda item: (-item[1], item[0]))
    lines = []
    for name, xp in pets[:20]:
        label = discord.utils.escape_markdown(name)
        icon = ui_emoji_text(bot, animal_emoji_key(name), "🐾") if bot is not None else "🐾"
        lines.append(f"{icon} {label} · **{xp:,} XP**")
    if len(pets) > 20:
        lines.append(f"Other pets · **{sum(xp for _, xp in pets[20:]):,} XP**")
    embed.description = "\n".join(lines) or "No per-pet XP recorded."
    if pets:
        embed.description = f"**{sum(xp for _, xp in pets):,} pet XP recorded**\n\n{embed.description}"
    if report["battle_xp"]:
        embed.add_field(name="Battle XP shown by OwO", value=f"**{report['battle_xp']:,} XP** · no per-pet breakdown", inline=False)
    rewards = report["rewards"]
    if rewards:
        embed.add_field(
            name="Boss rewards",
            value=" · ".join(f"**{rewards[key]:,}** {label}" for key, label in
                           (("weaponshard", "shards"), ("crate", "weapon crates"), ("bcrate", "boss crates"))
                           if rewards.get(key)),
            inline=False,
        )
    embed.set_footer(text="Bosses, normal hunts and battles only. HuntBot XP is excluded.")
    return embed


class GrindingReports(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = GrindingStore(DATABASE_FILE)
        self.enabled: set[int] = set()
        self.hunts: dict[int, list[tuple[float, int, int, tuple[str, ...]]]] = {}
        self.battles: asyncio.Queue[tuple[int, int, int]] = asyncio.Queue(maxsize=512)
        self.battle_task: asyncio.Task | None = None

    def queue_battle(self, user_id: int, message_id: int, xp: int) -> None:
        if not self.battles.full():
            self.battles.put_nowait((user_id, message_id, xp))

    async def record_battles(self) -> None:
        while True:
            user_id, message_id, xp = await self.battles.get()
            try:
                await self.record(user_id, "battle", str(message_id), discord.utils.snowflake_time(message_id), battle_xp=xp)
            except sqlite3.Error:
                logging.getLogger(__name__).exception("Could not store battle XP")

    def remember_hunt(self, message: discord.Message) -> None:
        now = time.monotonic()
        channel_id = message.channel.id
        pending = [item for item in self.hunts.get(channel_id, ()) if now - item[0] <= 20]
        pending.append((now, message.id, message.author.id, identity_tokens(message.author)))
        self.hunts[channel_id] = pending[-32:]
        if len(self.hunts) > 512:
            del self.hunts[next(iter(self.hunts))]

    def match_hunt(self, channel_id: int, result_id: int, actor: str) -> int | None:
        now = time.monotonic()
        candidates = [
            item for item in self.hunts.get(channel_id, ())
            if now - item[0] <= 20 and item[1] < result_id and battle_identity(actor) in item[3]
        ]
        return candidates[0][2] if len({item[2] for item in candidates}) == 1 else None

    async def cog_load(self) -> None:
        self.enabled = await asyncio.to_thread(self.store.initialize)
        self.daily.start()
        self.battle_task = asyncio.create_task(self.record_battles())

    def cog_unload(self) -> None:
        self.daily.cancel()
        if self.battle_task is not None:
            self.battle_task.cancel()

    async def record(self, user_id: int, source: str, event_id: str, event_at: datetime,
                     pets: dict[str, int] | None = None, rewards: dict[str, int] | None = None,
                     battle_xp: int = 0) -> None:
        if user_id not in self.enabled or not (pets or rewards or battle_xp):
            return
        day = event_at.astimezone(PACIFIC).date().isoformat()
        await asyncio.to_thread(self.store.record, user_id, day, source, event_id, pets or {}, rewards or {}, battle_xp)

    async def record_boss(self, user_id: int, guild_id: int, received: int, text: str) -> None:
        if user_id in self.enabled:
            pets, rewards = boss_rewards(text)
            await self.record(user_id, "boss", f"{guild_id}:{received}", datetime.fromtimestamp(received, PACIFIC), pets, rewards)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not self.enabled or message.guild is None:
            return
        if not message.author.bot:
            content = message.content or ""
            if not re.search(r"(?:hunt|catch|h)\s*$", content, re.I) or len(content) > 24:
                return
            prefix = await get_guild_owo_prefix(message.guild.id)
            if is_owo_prefixed_command(content, prefix, {"h", "hunt", "catch"}):
                self.remember_hunt(message)
            return
        if message.author.id != OWO_BOT_ID:
            return
        text = extract_message_text(message)
        pets = pet_xp(text, HUNT_XP_LINE)
        if not pets:
            return
        # Only use the actual hunt header or an explicit Discord command reply.
        header = FROM_OWO_HUNT.match(text.replace("*", "").replace("`", ""))
        if not header:
            return
        actor = header[1].strip("* ")
        reference = getattr(message.reference, "resolved", None)
        if isinstance(reference, discord.Message) and not reference.author.bot and reference.channel.id == message.channel.id:
            prefix = await get_guild_owo_prefix(message.guild.id)
            if not is_owo_prefixed_command(reference.content, prefix, {"h", "hunt", "catch"}):
                return
            owner_id = reference.author.id
        else:
            mention = re.fullmatch(r"<@!?(\d{15,22})>", actor)
            owner_id = int(mention[1]) if mention else self.match_hunt(message.channel.id, message.id, actor)
        if owner_id:
            await self.record(owner_id, "hunt", str(message.id), message.created_at, pets)

    @app_commands.command(name="grinding-report", description="View or turn on private daily grinding reports.")
    @app_commands.choices(action=[
        app_commands.Choice(name="View today's progress", value="view"),
        app_commands.Choice(name="View yesterday's report", value="yesterday"),
        app_commands.Choice(name="Turn on tracking and daily DMs", value="on"),
        app_commands.Choice(name="Stop tracking and daily DMs", value="off"),
    ])
    async def grinding_report(self, interaction: discord.Interaction, action: str = "view") -> None:
        await interaction.response.defer(ephemeral=True)
        user_id = interaction.user.id
        if action in {"on", "off"}:
            enabled = action == "on"
            await asyncio.to_thread(self.store.set_enabled, user_id, enabled)
            if enabled:
                self.enabled.add(user_id)
            else:
                self.enabled.discard(user_id)
            await interaction.followup.send("Daily grinding reports are on." if enabled else "Tracking and daily DMs are off.", ephemeral=True)
            return
        day = (datetime.now(PACIFIC).date() - timedelta(days=action == "yesterday")).isoformat()
        report = await asyncio.to_thread(self.store.report, day, user_id)
        await interaction.followup.send(embed=render_report(day, report, self.bot), ephemeral=True)

    @tasks.loop(minutes=5)
    async def daily(self) -> None:
        try:
            await self.deliver_daily()
        except sqlite3.Error:
            logging.getLogger(__name__).exception("Could not process daily grinding reports")

    async def deliver_daily(self) -> None:
        today = datetime.now(PACIFIC).date()
        day = (today - timedelta(days=1)).isoformat()
        rows = await asyncio.to_thread(
            self.store.query,
            """SELECT DISTINCT e.user_id FROM grinding_events e
               JOIN grinding_profiles p USING(user_id)
               LEFT JOIN grinding_deliveries d ON d.user_id=e.user_id AND d.day=e.day
               WHERE e.day=? AND d.user_id IS NULL LIMIT 50""",
            (day,),
        )
        for (user_id,) in rows:
            if user_id not in self.enabled:
                continue
            report = await asyncio.to_thread(self.store.report, day, user_id)
            await asyncio.to_thread(self.store.query, "INSERT OR IGNORE INTO grinding_deliveries VALUES (?, ?)", (day, user_id))
            if user_id not in self.enabled:
                continue
            try:
                user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
                await user.send(embed=render_report(day, report, self.bot), allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                continue
            await asyncio.sleep(0.4)
        cutoff = (today - timedelta(days=30)).isoformat()
        await asyncio.to_thread(self.store.query, "DELETE FROM grinding_events WHERE day < ?", (cutoff,))
        await asyncio.to_thread(self.store.query, "DELETE FROM grinding_deliveries WHERE day < ?", (cutoff,))

    @daily.before_loop
    async def before_daily(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GrindingReports(bot))
