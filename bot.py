from __future__ import annotations

import asyncio
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "bot.log"
BOT_DESCRIPTION = (
    "OwO Boss Helper generates ordered Neon boss commands, tracks guild-boss "
    "cooldowns, tickets, Neon weapon dex queues, public animal facts, and trusted team guides."
)


def configure_logging() -> None:
    """Log useful bot activity to both the console and a rotating file."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


configure_logging()
logger = logging.getLogger("owo_boss_helper")

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing. Add it to your .env file.")

intents = discord.Intents.default()
intents.guilds = True
intents.messages = True
intents.message_content = True
intents.reactions = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned,
    intents=intents,
    help_command=None,
    description=BOT_DESCRIPTION,
)

_commands_synced = False


@bot.event
async def on_ready() -> None:
    global _commands_synced

    logger.info("Logged in as %s (ID: %s)", bot.user, getattr(bot.user, "id", "unknown"))
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="OwO guild bosses • /setup-guide",
        )
    )

    if _commands_synced:
        return

    try:
        synced = await bot.tree.sync()
        _commands_synced = True
        logger.info("Synced %s slash command(s)", len(synced))
    except Exception:
        logger.exception("Failed to sync slash commands")


async def main() -> None:
    async with bot:
        await bot.load_extension("cogs.ui_emojis")
        logger.info("Application emoji manager loaded")
        await bot.load_extension("cogs.animal_dex")
        logger.info("Public animal dex catalog loaded")
        await bot.load_extension("cogs.team_guides")
        logger.info("Trusted team guide manager loaded")
        await bot.load_extension("cogs.emoji_tools")
        logger.info("Guide emoji reference and owner replacement tools loaded")
        await bot.load_extension("cogs.boss_generator")
        logger.info("Boss generator and cooldown tracker loaded")
        await bot.load_extension("cogs.boss_notifications")
        logger.info("Opt-in boss reward and outcome notifications loaded")
        await bot.load_extension("cogs.team_templates")
        logger.info("Team template manager loaded")
        await bot.load_extension("cogs.xp_tools")
        await bot.load_extension("cogs.grinding_report")
        logger.info("Pet XP calculator and Knowledge reminders loaded")
        await bot.load_extension("cogs.ticket_tracker")
        logger.info("Boss ticket tracker loaded")
        await bot.load_extension("cogs.neon_weapons")
        logger.info("Neon weapon scanner loaded")
        await bot.load_extension("cogs.rng")
        logger.info("Random-number helper loaded")
        await bot.load_extension("cogs.tapdeck")
        logger.info("TapDeck Lite information card loaded")
        await bot.load_extension("cogs.bot_info")
        logger.info("Bot information and developer statistics loaded")
        await bot.load_extension("cogs.topgg_votes")
        logger.info("Top.gg voting and optional reminders loaded")
        await bot.start(TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
