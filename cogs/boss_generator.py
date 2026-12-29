"""
cogs/boss_generator.py — automatic OwO boss command generator and cooldown tracker.

Generator:
- Watches only exact OwO boss-inventory commands after whitespace is removed:
  `owobossi` and `wbossi` (so `owo boss i`, `owoboss i`, `w boss i`, etc. work).
- Reads the three paginated OwO boss cards, orders them by the visible 1/3–3/3 counter, and posts the Neon battle command.

Cooldown tracker:
- Uses gateway payloads to discover status cards only while a boss is active or can spawn.
- Starts a 5-minute cooldown only when a guild boss is defeated.
- Marks the guild ready immediately when a boss escapes; escapes have no cooldown.
- Announces newly detected guild bosses and supports `H help`, `H boss cd`, and `H boss cooldown`.
- Writes runtime activity to the rotating log configured by bot.py.
"""

from __future__ import annotations

import asyncio
from .boss_lock import (
    BossLockMixin, NOTICE_DEPTH, active_key, locked, new_occurrence, remember, status_key,
)
from .boss_automod import enabled as moderation_enabled
import os
from copy import deepcopy
from functools import lru_cache
from .boss_media import BossMedia
import io
import json
import logging
import random
import re
import time
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
import discord
from PIL import Image
from discord import app_commands
from discord.ext import commands

from .battle_log_hp import (
    BattleLogHP,
    command_hp,
    extract_battle_log_hp,
    extract_battle_log_uuids_from_payload,
    replace_command_hp,
)
from .helper_prefix import (
    HELPER_PREFIX_DEFAULT,
    MAX_HELPER_PREFIX_LENGTH,
    get_guild_helper_prefix,
    helper_alias,
    helper_command,
    matches_helper_command,
    normalize_helper_prefix,
    parse_helper_command_argument,
    set_guild_helper_prefix,
)
from .message_utils import safe_reply
from .team_guides import (
    render_guide_markdown,
    truncate_rendered_text,
    unresolved_guide_variables,
)
from .owo_prefix import (
    OWO_PREFIX_DEFAULT,
    get_guild_owo_prefix,
    is_owo_prefixed_command,
    is_possible_owo_prefixed_command,
    owo_command,
)
from .ui_emojis import ensure_ui_emojis, ui_emoji_text


logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# CONSTANTS & CONFIG
# ──────────────────────────────────────────────────────────────

DEFAULT_HP = "100000"
LVL_RE = re.compile(r"Lvl\s+\d+", re.I)
PAGE_POSITION_RE = re.compile(r"^\s*([1-3])\s*/\s*3\s*$")
PAGE_POSITION_SEARCH_RE = re.compile(r"(?<!\d)([1-3])\s*/\s*3(?!\d)")

# Official verified OwO Bot user ID.
OWO_BOT_ID = 408785106942164992

# OwO command suffixes accepted after all whitespace is removed. The actual
# short prefix is read per server from the shared OwO prefix setting.
BOSS_TRIGGER_SUFFIXES = {"bossi"}

# Lightweight public helper commands. Whitespace and capitalization are ignored.
PREFIX_COOLDOWN_TRIGGERS = {"hbosscd", "hbosscooldown"}
PREFIX_BOSS_REPORT_TRIGGERS = {"hbossreport"}
PREFIX_BOSS_LEADERBOARD_TRIGGERS = {"htop", "hleaderboard", "hbossleaderboard"}
PREFIX_SETUP_TRIGGERS = {"hsetup", "hsetupguide"}
BOSS_DECISION_HIT_TRIGGERS = {"hbosshit", "hsethit"}
BOSS_DECISION_SKIP_TRIGGERS = {"hbossskip", "hskipboss", "hsetskip"}

SESSION_TIMEOUT_SECONDS = 180
BOSS_COOLDOWN_SECONDS = 5 * 60
OUTCOME_DEDUP_SECONDS = 20
OUTCOME_SETTLE_SECONDS = 1.25
BOSS_OUTCOME_WINDOW_SKEW_SECONDS = 90
BOSS_WATCH_INTERVAL_SECONDS = 5 * 60
BOSS_MESSAGE_FETCH_CACHE_SECONDS = 2.0
BOSS_MESSAGE_FETCH_CACHE_LIMIT = 512
BOSS_COMMAND_UNBOUND_MAX_AGE_SECONDS = 20 * 60
BOSS_COMMAND_BOUND_MAX_AGE_SECONDS = 4 * 60 * 60
BOSS_HP_RECONCILE_SECONDS = 5 * 60
BATTLE_LOG_SUCCESS_CACHE_SECONDS = 6 * 60 * 60
BATTLE_LOG_FAILURE_CACHE_SECONDS = 5
BATTLE_LOG_MAX_LINKS = 40
BATTLE_LOG_MAX_RESPONSE_BYTES = 6 * 1024 * 1024
BATTLE_LOG_API_URLS = (
    "https://owobot.com/api/battle-log/{uuid}",
    "https://logs.owobot.com/logs/{uuid}",
)
PACIFIC = ZoneInfo("America/Los_Angeles")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COOLDOWN_CONFIG_FILE = PROJECT_ROOT / "boss_cooldown_config.json"
HP_TEMPLATE_DIR = PROJECT_ROOT / "assets" / "hp_digits"


def current_boss_report_cycle(now: datetime | None = None) -> str:
    current = (now or datetime.now(tz=PACIFIC)).astimezone(PACIFIC)
    return current.date().isoformat()


def boss_report_cycle_bounds(cycle: str) -> tuple[int, int]:
    day = date.fromisoformat(cycle)
    start = datetime.combine(day, datetime_time.min, tzinfo=PACIFIC)
    end = datetime.combine(day + timedelta(days=1), datetime_time.min, tzinfo=PACIFIC)
    return int(start.timestamp()), int(end.timestamp())


def next_boss_report_reset_timestamp(now: datetime | None = None) -> int:
    current = (now or datetime.now(tz=PACIFIC)).astimezone(PACIFIC)
    next_day = current.date() + timedelta(days=1)
    return boss_report_cycle_bounds(next_day.isoformat())[0]


def parse_boss_decision_command(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> str | None:
    if matches_helper_command(content, helper_prefix, BOSS_DECISION_HIT_TRIGGERS):
        return "hit"
    if matches_helper_command(content, helper_prefix, BOSS_DECISION_SKIP_TRIGGERS):
        return "skip"
    return None


def parse_boss_sticky_command(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> str | None:
    if matches_helper_command(content, helper_prefix, {"hstickyclear", "hclearsticky"}):
        return "clear"
    if matches_helper_command(content, helper_prefix, {"hstickyoff"}):
        return "off"
    if matches_helper_command(content, helper_prefix, {"hstickyon"}):
        return "on"
    if matches_helper_command(content, helper_prefix, {"hsticky"}):
        return "set"
    return None


def is_boss_trigger(content: str, owo_prefix: str = OWO_PREFIX_DEFAULT) -> bool:
    """Accept `owo boss i` or this server's configured short OwO prefix."""
    return is_owo_prefixed_command(content, owo_prefix, BOSS_TRIGGER_SUFFIXES)


def is_prefix_cooldown_trigger(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> bool:
    """Accept `H boss cd` and `H boss cooldown`, case-insensitively."""
    return matches_helper_command(content, helper_prefix, PREFIX_COOLDOWN_TRIGGERS)


def is_prefix_boss_report_trigger(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> bool:
    """Accept `H boss report`, with optional whitespace and any configured prefix."""
    return matches_helper_command(content, helper_prefix, PREFIX_BOSS_REPORT_TRIGGERS)


def is_prefix_help_trigger(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> bool:
    """Accept `H help` at the start and ignore any following text."""
    return parse_helper_command_argument(
        content,
        helper_prefix,
        {"h help", "hhelp"},
    ) is not None


def is_prefix_setup_trigger(
    content: str,
    helper_prefix: str = HELPER_PREFIX_DEFAULT,
) -> bool:
    """Accept `H setup` and `H setup guide`, case-insensitively."""
    return matches_helper_command(content, helper_prefix, PREFIX_SETUP_TRIGGERS)


def load_cooldown_config() -> dict[str, dict[str, Any]]:
    if not COOLDOWN_CONFIG_FILE.exists():
        return {}
    try:
        data = json.loads(COOLDOWN_CONFIG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_cooldown_config(data: dict[str, dict[str, Any]]) -> None:
    """Write config atomically so an interrupted write does not corrupt it."""
    temp_file = COOLDOWN_CONFIG_FILE.with_suffix(".json.tmp")
    with temp_file.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(data, separators=(",", ":")))
        stream.flush()
        os.fsync(stream.fileno())
    temp_file.replace(COOLDOWN_CONFIG_FILE)
    if os.name == "posix":
        fd = os.open(COOLDOWN_CONFIG_FILE.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


# These intentionally use past-tense result wording to avoid matching instructions
# such as "defeat the boss".
DEFEATED_PATTERNS = (
    re.compile(r"\b(?:the\s+|guild\s+)?boss\b.{0,160}\b(?:has\s+been\s+|was\s+)?(?:defeated|slain|killed)\b", re.I),
    re.compile(r"\b(?:defeated|slain|killed)\b.{0,160}\b(?:the\s+|guild\s+)?boss\b", re.I),
    re.compile(r"\b(?:the\s+|guild\s+)?boss\b.{0,160}\bhas\s+fallen\b", re.I),
)

ESCAPED_PATTERNS = (
    re.compile(r"\b(?:the\s+|guild\s+)?boss\b.{0,160}\b(?:has\s+|was\s+)?(?:escaped|fled|ran\s+away)\b", re.I),
    re.compile(r"\b(?:escaped|fled|ran\s+away)\b.{0,160}\b(?:the\s+|guild\s+)?boss\b", re.I),
    re.compile(r"\b(?:the\s+|guild\s+)?boss\b.{0,160}\bgot\s+away\b", re.I),
)


ACTIVE_REWARD_DEFEATED_PATTERN = re.compile(
    r"(?<!\w)\d[\d,]*(?:\s|[*_~`]){0,12}defeated\b",
    re.I,
)


def is_active_boss_summary_text(text: str) -> bool:
    """Recognize OwO's new active boss summary, including reward counters."""
    normalized = re.sub(r"\s+", " ", text or "").strip().lower()
    return bool(
        ("guild boss appeared" in normalized or "top 10 damage dealt" in normalized)
        and re.search(r"\bruns\s+away\b", normalized)
        and "fighters" in normalized
        and ACTIVE_REWARD_DEFEATED_PATTERN.search(normalized)
    )


def detect_boss_outcome(text: str) -> str | None:
    """Return `defeated`, `escaped`, or None from an OwO message's full text."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if not normalized:
        return None

    # OwO's August 2026 active card added a reward statistic such as
    # ``3,020 defeated``. It describes the guild's historical reward count, not
    # this boss's outcome, so remove only that numeric statistic before applying
    # the past-tense result patterns. Explicit wording such as "boss was defeated"
    # remains detectable in the same payload.
    outcome_text = ACTIVE_REWARD_DEFEATED_PATTERN.sub("", normalized)
    if any(pattern.search(outcome_text) for pattern in DEFEATED_PATTERNS):
        return "defeated"
    if any(pattern.search(outcome_text) for pattern in ESCAPED_PATTERNS):
        return "escaped"
    return None


WEAPON_MAP = {
    "great sword":"sword","greatsword":"sword","sword":"sword",
    "healing staff":"hstaff","heal staff":"hstaff","hstaff":"hstaff",
    "bow":"bow",
    "rune of the forgotten":"rune","forgotten rune":"rune","rune":"rune",
    "defender s aegis":"shield","defenders aegis":"shield","aegis":"shield","shield":"shield",
    "orb of potency":"orb","potency orb":"orb","orb":"orb",
    "vampiric staff":"vstaff","vamp staff":"vstaff","vstaff":"vstaff",
    "poison dagger":"pd","dagger":"pd","pd":"pd",
    "wand of absorption":"wand","absorption wand":"wand","wand":"wand",
    "flame staff":"fstaff","fire staff":"fstaff","fstaff":"fstaff",
    "energy staff":"estaff","estaff":"estaff",
    "spirit staff":"sstaff","sstaff":"sstaff",
    "arcane scepter":"ascept","scepter":"ascept","ascept":"ascept",
    "resurrection staff":"rstaff","res staff":"rstaff","rstaff":"rstaff",
    "glacial axe":"axe","axe":"axe",
    "vanguard s banner":"vban","banner":"vban","vban":"vban",
    "culling scythe":"sythe","scythe":"sythe","sythe":"sythe",
    "rune of celebration":"crune","celebration rune":"crune","crune":"crune",
    "staff of purity":"pstaff","purity staff":"pstaff","pstaff":"pstaff",
    "leeching scythe":"lsy","leech scythe":"lsy","lsy":"lsy",
    "foul fish":"ffish","fishing rod":"ffish","fish":"ffish","ffish":"ffish",
    "rune of luck":"lrune","luck rune":"lrune","lrune":"lrune",
    "staff of corruption":"cstaff","corruption staff":"cstaff","cstaff":"cstaff",
    "soul tithe":"soul","soul":"soul",
    "briar heart staff":"bhstaff","briar-heart staff":"bhstaff","bhstaff":"bhstaff",
    "arbiter s edge":"aedge","arbiter edge":"aedge","edge":"aedge","aedge":"aedge",
    "wounding crossbow":"xbow","crossbow":"xbow","xbow":"xbow",
    "bleeding gaze":"bgaz","gaze":"bgaz","bgaz":"bgaz",
    "conduit claw":"cclaw","claw":"cclaw","cclaw":"cclaw",
}

PASSIVE_MAP = {
    "strength":"str","str":"str",
    "magic":"mag","mag":"mag",
    "health point":"hp","health":"hp","hp":"hp",
    "weapon point":"wp","wp":"wp",
    "physical resistance":"pr","pr":"pr",
    "magic resistance":"mr","magical resistance":"mr","mr":"mr",
    "lifesteal":"ls","ls":"ls",
    "thorns":"th","th":"th",
    "mana tap":"mtap","mtap":"mtap",
    "absolve":"absv","absv":"absv",
    "safeguard":"sg","sg":"sg",
    "critical":"crit","crit":"crit",
    "discharge":"dc","dc":"dc",
    "kamikaze":"kk","kk":"kk",
    "regeneration":"hgen","regen":"hgen","hgen":"hgen",
    "energize":"wgen","wgen":"wgen",
    "sprout":"sprout","sprt":"sprout",
    "enrage":"enrage","enra":"enrage",
    "sacrifice":"sac","sac":"sac",
    "snail":"snail",
    "knowledge":"kno","kno":"kno",
    "giant slayer":"gslay","gslay":"gslay",
    "adaptation":"adapt","adapt":"adapt",
    "resonance":"res","reso":"res","res":"res",
    "living hive":"swarm","swarm":"swarm",
    "lone wolf":"lwolf","lwolf":"lwolf",
    "double strike":"ds","ds":"ds",
    "frost armor":"fr","fr":"fr",
}

RARITIES_SET = {
    "common","uncommon","rare","epic","mythical","legendary",
    "fabled","hidden","special","patreon","gem","bot","distorted",
}
REMOVE_WORDS = {
    "pristine","fine","decent","worn","unknown","empowered","unempowered",
    "used","new","old","broken","damaged","poor","good","excellent","perfect",
}
EXACT_WEAR_MULTIPLIER = {
    "WORN":1,"DECENT":1.01,"FINE":1.03,"PRISTINE":1.05,"UNKNOWN":1,
}
EXACT_MODIFIER_WORDS = {
    "Worn","Decent","Fine","Pristine","Unknown",
    "Common","Uncommon","Rare","Epic","Legendary","Mythic","Mythical",
    "Divine","Fabled","Empowered","Shiny","Boss",
}
EXACT_WEAPONS = {
    "Great Sword":          {"values":[[35,55],[200,100]],                             "alias":"sword"},
    "Healing Staff":        {"values":[[110,160],[225,150]],                           "alias":"hstaff"},
    "Bow":                  {"values":[[110,160],[220,120]],                           "alias":"bow"},
    "Rune of the Forgotten":{"values":[[5,15]],                                        "alias":"rune"},
    "Defender's Aegis":     {"values":[[30,50],[250,150]],                             "alias":"shield"},
    "Orb of Potency":       {"values":[],                                              "alias":"orb"},
    "Vampiric Staff":       {"values":[[25,45],[190,90]],                              "alias":"vstaff"},
    "Poison Dagger":        {"values":[[70,100],[30,50],[200,100]],                    "alias":"pd"},
    "Wand of Absorption":   {"values":[[80,115],[20,40],[250,150]],                    "alias":"wand"},
    "Flame Staff":          {"values":[[75,95],[20,40],[70,100],[200,100]],             "alias":"fstaff"},
    "Energy Staff":         {"values":[[35,65],[200,100]],                             "alias":"estaff"},
    "Spirit Staff":         {"values":[[30,50],[20,30],[250,150]],                     "alias":"sstaff"},
    "Arcane Scepter":       {"values":[[65,95],[200,125]],                             "alias":"ascept"},
    "Resurrection Staff":   {"values":[[60,90],[400,300]],                             "alias":"rstaff"},
    "Glacial Axe":          {"values":[[40,60],[260,160]],                             "alias":"axe"},
    "Vanguard's Banner":    {"values":[[15,25],[25,35],[40,50],[290,235]],             "alias":"vban"},
    "Culling Scythe":       {"values":[[70,100],[45,75],[200,100]],                    "alias":"sythe"},
    "Rune of Celebration":  {"values":[[20,45],[15,35],[200,100]],                     "alias":"crune"},
    "Staff of Purity":      {"values":[[50,100],[15,25],[250,150]],                    "alias":"pstaff"},
    "Leeching Scythe":      {"values":[[50,80],[40,60],[30,60],[30,60],[230,130]],     "alias":"lsy"},
    "Foul Fish":            {"values":[[50,80],[20,50],[280,180]],                     "alias":"ffish"},
    "Rune of Luck":         {"values":[[1,40],[1,40],[1,40],[1,40],[1,40],[200,100]], "alias":"lrune"},
    "Staff of Corruption":  {"values":[[70,50],[80,120],[250,150]],                    "alias":"cstaff"},
    "Soul Tithe":           {"values":[[10,25],[0.35,0.45],[100,50]],                  "alias":"soul"},
    "Briar-Heart Staff":    {"values":[[25,50],[20,30],[20,30],[240,140]],             "alias":"bhstaff"},
    "Arbiter's Edge":       {"values":[[10,20],[20,30],[225,125]],                     "alias":"aedge"},
    "Wounding Crossbow":    {"values":[[220,300],[10,25],[480,280]],                   "alias":"xbow"},
    "Bleeding Gaze":        {"values":[[30,50],[20,40],[150,200],[20,10]],             "alias":"bgaz"},
    "Conduit Claw":         {"values":[[20,50],[120,170],[200,100]],                   "alias":"cclaw"},
}
EXACT_PASSIVES = {
    "Strength":           {"values":[[5,20]],          "alias":"str"},
    "Magic":              {"values":[[5,20]],          "alias":"mag"},
    "Health Point":       {"values":[[5,20]],          "alias":"hp"},
    "Weapon Point":       {"values":[[10,30]],         "alias":"wp"},
    "Physical Resistance":{"values":[[15,35]],         "alias":"pr"},
    "Magical Resistance": {"values":[[15,35]],         "alias":"mr"},
    "Magic Resistance":   {"values":[[15,35]],         "alias":"mr"},
    "Lifesteal":          {"values":[[15,35]],         "alias":"ls"},
    "Thorns":             {"values":[[15,35]],         "alias":"th"},
    "Mana Tap":           {"values":[[15,30]],         "alias":"mtap"},
    "Absolve":            {"values":[[60,80]],         "alias":"absv"},
    "Safeguard":          {"values":[[20,40]],         "alias":"sg"},
    "Critical":           {"values":[[10,30],[25,50]], "alias":"crit"},
    "Discharge":          {"values":[[110,150]],       "alias":"dc"},
    "Kamikaze":           {"values":[[50,75]],         "alias":"kk"},
    "Regeneration":       {"values":[[5,10]],          "alias":"hgen"},
    "Energize":           {"values":[[20,40]],         "alias":"wgen"},
    "Sprout":             {"values":[[20,40]],         "alias":"sprout"},
    "Enrage":             {"values":[[2,5]],           "alias":"enrage"},
    "Snail":              {"values":[[5,15]],          "alias":"snail"},
    "Sacrifice":          {"values":[[25,50],[15,35]], "alias":"sac"},
    "Knowledge":          {"values":[[5,15]],          "alias":"kno"},
    "Giant Slayer":       {"values":[[10,25]],         "alias":"gslay"},
    "Adaptation":         {"values":[[5,10],[5,10]],   "alias":"adapt"},
    "Resonance":          {"values":[[5,10],[5,10]],   "alias":"res"},
    "Living Hive":        {"values":[[8,2],[2,8]],     "alias":"swarm"},
    "Lone Wolf":          {"values":[[10,30],[10,30]], "alias":"lwolf"},
    "Double Strike":      {"values":[[10,25],[15,30],[35,20]],"alias":"ds"},
    "Frost Armor":        {"values":[[10,20]],         "alias":"fr"},
}


# ──────────────────────────────────────────────────────────────
#  LOW-LEVEL HELPERS
# ──────────────────────────────────────────────────────────────

def normalize_name(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"<:[^>]+>"," ",value)
    value = value.replace("\u2019","'").replace("`","")
    value = re.sub(r"['\u2018]"," ",value)
    value = re.sub(r"[^a-z0-9\s-]"," ",value)
    value = value.replace("-"," ")
    return re.sub(r"\s+"," ",value).strip()


def normalize_hp(value: str) -> str:
    value = value.strip().lower().replace(",","")
    if not value: return DEFAULT_HP
    if value.endswith("k"):
        try: return str(int(float(value[:-1])*1000))
        except ValueError: return DEFAULT_HP
    try: int(value); return value
    except ValueError: return DEFAULT_HP


def clean_weapon_name(raw: str) -> tuple:
    cleaned = normalize_name(raw)
    for pat in [r"\bquality\b.*",r"\bwear\b.*",r"\btype\b.*",
                r"\bkills\b.*",r"\bweapon cost\b.*"]:
        cleaned = re.sub(pat,"",cleaned).strip()
    words = [w for w in cleaned.split() if w not in RARITIES_SET and w not in REMOVE_WORDS]
    name  = " ".join(words).strip()
    if name in WEAPON_MAP: return WEAPON_MAP[name], None
    fallback = name.replace(" ","")
    return fallback, f"Unknown weapon: '{raw.strip()}' → fallback: '{fallback}'"


_EXACT_WEAPON_BY_NORM  = {normalize_name(k):k for k in EXACT_WEAPONS}
_EXACT_PASSIVE_BY_NORM = {normalize_name(k):k for k in EXACT_PASSIVES}



# ──────────────────────────────────────────────────────────────
# MESSAGE / COMPONENTS-V2 EXTRACTION
# ──────────────────────────────────────────────────────────────


def _build_parse_text(boss_title: str, description: str) -> str:
    if re.match(r"##\s*Lvl\s*\d+", (description or "").strip(), re.I):
        return description
    return f"## {boss_title}\n{description}"


def extract_text_from_components(components: list) -> str:
    """Recursively collect text from Discord components-v2 payloads."""
    chunks: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            content = node.get("content")
            if isinstance(content, str) and content:
                chunks.append(content)
            for key in ("components", "accessory"):
                if key in node:
                    walk(node[key])
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(components)
    return "\n".join(chunks)


def _find_boss_title_from_content(content: str) -> str:
    for line in (content or "").split("\n")[:8]:
        clean = re.sub(r"[#*_`]", "", line).strip()
        if LVL_RE.search(clean):
            return clean
    return ""


def _find_boss_title_dict(embed: dict[str, Any]) -> str:
    title = str(embed.get("title") or "").strip()
    if LVL_RE.search(title):
        return title

    author = embed.get("author") or {}
    author_name = str(author.get("name") or "").strip()
    if LVL_RE.search(author_name):
        return author_name

    description = str(embed.get("description") or "")
    return _find_boss_title_from_content(description)


async def fetch_raw_message(bot: commands.Bot, channel_id: int, message_id: int) -> dict[str, Any] | None:
    """Fetch raw message JSON so components-v2 text is available."""
    try:
        route = discord.http.Route(
            "GET",
            "/channels/{channel_id}/messages/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        return await bot.http.request(route)
    except discord.NotFound:
        logger.info("Raw message %s no longer exists", message_id)
        return None
    except (discord.Forbidden, discord.HTTPException) as exc:
        logger.warning("Could not read raw message %s: %s", message_id, exc)
        return None


async def read_bounded_http_body(response: aiohttp.ClientResponse, max_bytes: int) -> bytes:
    """Read every HTTP chunk while enforcing a decoded response-size limit."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.content.iter_chunked(64 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("HTTP response body exceeds the configured limit.")
        chunks.append(chunk)
    return b"".join(chunks)


def message_to_raw_data(message: discord.Message) -> dict[str, Any]:
    """Build raw-like data from the gateway Message without another API request.

    Discord already sends message content, embeds, Components V2, and attachments
    over the gateway. Using that payload for discovery prevents one REST GET for
    every OwO response in busy grinding channels.
    """
    components: list[dict[str, Any]] = []
    for component in getattr(message, "components", []) or []:
        to_dict = getattr(component, "to_dict", None)
        if callable(to_dict):
            try:
                components.append(to_dict())
            except Exception:
                continue

    attachments: list[dict[str, Any]] = []
    for attachment in getattr(message, "attachments", []) or []:
        attachments.append(
            {
                "id": str(getattr(attachment, "id", "")),
                "filename": getattr(attachment, "filename", ""),
                "url": getattr(attachment, "url", ""),
                "proxy_url": getattr(attachment, "proxy_url", ""),
                "content_type": getattr(attachment, "content_type", None),
            }
        )

    created_at = getattr(message, "created_at", None)
    edited_at = getattr(message, "edited_at", None)
    return {
        "id": str(message.id),
        "channel_id": str(message.channel.id),
        "guild_id": str(message.guild.id) if message.guild else None,
        "author": {"id": str(message.author.id)},
        "content": message.content or "",
        "embeds": [embed.to_dict() for embed in message.embeds],
        "components": components,
        "attachments": attachments,
        "timestamp": created_at.isoformat() if created_at else None,
        "edited_timestamp": edited_at.isoformat() if edited_at else None,
    }


def extract_all_text_from_raw(data: dict[str, Any]) -> str:
    """Combine content, embed text, fields, and components-v2 text."""
    chunks: list[str] = []

    content = data.get("content")
    if isinstance(content, str) and content:
        chunks.append(content)

    for embed in data.get("embeds", []):
        for value in (
            embed.get("title"),
            embed.get("description"),
            (embed.get("author") or {}).get("name"),
            (embed.get("footer") or {}).get("text"),
        ):
            if isinstance(value, str) and value:
                chunks.append(value)
        for field in embed.get("fields", []):
            name = field.get("name")
            value = field.get("value")
            if isinstance(name, str) and name:
                chunks.append(name)
            if isinstance(value, str) and value:
                chunks.append(value)

    component_text = extract_text_from_components(data.get("components", []))
    if component_text:
        chunks.append(component_text)

    return "\n".join(chunks)


def extract_boss_page_number(data: dict[str, Any]) -> int | None:
    """Read OwO's visible `1/3`, `2/3`, or `3/3` page indicator.

    OwO normally stores the page counter as a button label inside the message's
    component tree. The recursive walk also supports nested components-v2 layouts.
    A limited text fallback is included in case OwO moves the counter into message
    content or an embed footer later.
    """
    component_matches: list[int] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            # Button labels are the authoritative source. Check other short string
            # values too because Discord component layouts can change over time.
            for key, value in node.items():
                if isinstance(value, str):
                    match = PAGE_POSITION_RE.fullmatch(value)
                    if match:
                        component_matches.append(int(match.group(1)))
                elif isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data.get("components", []))
    if component_matches:
        return component_matches[0]

    # Conservative fallback outside components.
    fallback_chunks: list[str] = []
    content = data.get("content")
    if isinstance(content, str):
        fallback_chunks.append(content)

    for embed in data.get("embeds", []):
        for value in (
            embed.get("title"),
            embed.get("description"),
            (embed.get("footer") or {}).get("text"),
        ):
            if isinstance(value, str):
                fallback_chunks.append(value)

    for chunk in fallback_chunks:
        match = PAGE_POSITION_SEARCH_RE.search(chunk)
        if match:
            return int(match.group(1))

    return None



def extract_media_urls(data: dict[str, Any]) -> list[str]:
    """Collect image/media URLs from embeds and Components V2 payloads."""
    urls: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value.startswith(("https://", "http://")):
            if value not in urls:
                urls.append(value)

    for embed in data.get("embeds", []):
        for key in ("image", "thumbnail"):
            obj = embed.get(key) or {}
            add(obj.get("url"))
            add(obj.get("proxy_url"))

    for attachment in data.get("attachments", []):
        if isinstance(attachment, dict):
            add(attachment.get("url"))
            add(attachment.get("proxy_url"))

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            media = node.get("media")
            if isinstance(media, dict):
                add(media.get("url"))
                add(media.get("proxy_url"))
            attachment = node.get("attachment")
            if isinstance(attachment, dict):
                add(attachment.get("url"))
                add(attachment.get("proxy_url"))
            # Some payloads expose the URL directly on a media-gallery item.
            if node.get("type") in (11, 12, 13):
                add(node.get("url"))
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data.get("components", []))
    return urls


def _normalize_glyph(mask: list[list[bool]]) -> Image.Image | None:
    """Trim and center one binary glyph on the same canvas as our templates."""
    if not mask or not mask[0]:
        return None
    h, w = len(mask), len(mask[0])
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            if mask[y][x]:
                xs.append(x); ys.append(y)
    if not xs:
        return None
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    glyph = Image.new("L", (right-left+1, bottom-top+1), 0)
    px = glyph.load()
    for y in range(top, bottom+1):
        for x in range(left, right+1):
            if mask[y][x]:
                px[x-left, y-top] = 255
    # Preserve pixel-art edges. Scale down only if an unexpected larger image appears.
    if glyph.width > 14 or glyph.height > 18:
        ratio = min(14/glyph.width, 18/glyph.height)
        glyph = glyph.resize((max(1, round(glyph.width*ratio)), max(1, round(glyph.height*ratio))), Image.Resampling.NEAREST)
    canvas = Image.new("L", (16, 20), 0)
    canvas.paste(glyph, ((16-glyph.width)//2, (20-glyph.height)//2))
    return canvas


def load_hp_templates() -> dict[str, list[Image.Image]]:
    templates: dict[str, list[Image.Image]] = {}
    if not HP_TEMPLATE_DIR.exists():
        return templates
    for path in HP_TEMPLATE_DIR.glob("*.png"):
        name = path.stem.split("_", 1)[0]
        char = "/" if name == "slash" else "," if name == "comma" else name
        try:
            templates.setdefault(char, []).append(Image.open(path).convert("L"))
        except OSError:
            continue
    return templates


def _glyph_similarity(a: Image.Image, b: Image.Image) -> float:
    # Same >127 threshold and intersection/union, one bit per byte.
    left, right = _mask(a.tobytes()), _mask(b.tobytes())
    union = (left | right).bit_count()
    return (left & right).bit_count() / union if union else 0.0


_THRESHOLD = bytes([0] * 128 + [1] * 128)


@lru_cache(maxsize=2048)
def _mask(pixels: bytes) -> int:
    return int.from_bytes(pixels.translate(_THRESHOLD), "little")


def _best_glyph_match(
    glyph: Image.Image,
    templates: dict[str, list[Image.Image]],
    allowed_chars: set[str] | None = None,
) -> tuple[str | None, float]:
    """Return the best matching template character and its similarity score."""
    best_char: str | None = None
    best_score = -1.0
    for char, options in templates.items():
        if allowed_chars is not None and char not in allowed_chars:
            continue
        score = max(_glyph_similarity(glyph, template) for template in options)
        if score > best_score:
            best_char, best_score = char, score
    return best_char, best_score


def _recognize_hp_punctuation_run(
    glyph_mask: list[list[bool]],
    templates: dict[str, list[Image.Image]],
) -> list[tuple[str, float]] | None:
    """Split a run when OwO's comma touches one or more adjacent digits.

    A comma followed by the narrow digit ``1`` is only five pixels wide. Keep the
    strict comma-count and per-glyph confidence checks below, but do not discard
    that compact compound before segmentation.
    """
    width = len(glyph_mask[0]) if glyph_mask else 0
    if width < 5:
        return None

    allowed_chars = set("0123456789,")
    min_segment_width = 2  # OwO's comma is only two pixels wide.
    max_segment_width = 10
    max_parts = min(6, width // min_segment_width)
    segment_cache: dict[tuple[int, int], tuple[str, float] | None] = {}

    def match_segment(left: int, right: int) -> tuple[str, float] | None:
        key = (left, right)
        if key in segment_cache:
            return segment_cache[key]
        segment = _normalize_glyph([row[left:right] for row in glyph_mask])
        if segment is None:
            segment_cache[key] = None
            return None
        char, score = _best_glyph_match(segment, templates, allowed_chars)
        result = (char, score) if char is not None else None
        segment_cache[key] = result
        return result

    best_parts: list[tuple[str, float]] | None = None
    best_quality = -1.0
    for part_count in range(2, max_parts + 1):
        memo: dict[
            tuple[int, int],
            tuple[list[tuple[str, float]], float] | None,
        ] = {}

        def solve(
            position: int,
            remaining: int,
        ) -> tuple[list[tuple[str, float]], float] | None:
            key = (position, remaining)
            if key in memo:
                return memo[key]
            columns_left = width - position
            if (
                columns_left < remaining * min_segment_width
                or columns_left > remaining * max_segment_width
            ):
                memo[key] = None
                return None
            if remaining == 1:
                matched = match_segment(position, width)
                if matched is None:
                    memo[key] = None
                    return None
                memo[key] = ([matched], matched[1])
                return memo[key]

            best: tuple[list[tuple[str, float]], float] | None = None
            minimum_end = position + min_segment_width
            maximum_end = min(
                position + max_segment_width,
                width - (remaining - 1) * min_segment_width,
            )
            for end_at in range(minimum_end, maximum_end + 1):
                matched = match_segment(position, end_at)
                if matched is None:
                    continue
                tail = solve(end_at, remaining - 1)
                if tail is None:
                    continue
                tail_parts, tail_score = tail
                option = ([matched, *tail_parts], matched[1] + tail_score)
                if best is None or option[1] > best[1]:
                    best = option
            memo[key] = best
            return best

        candidate = solve(0, part_count)
        if candidate is None:
            continue
        parts, total_score = candidate
        chars = [char for char, _ in parts]
        scores = [score for _, score in parts]
        average_score = total_score / part_count
        minimum_score = min(scores)
        if (
            chars.count(",") != 1
            or not any(char.isdigit() for char in chars)
            or minimum_score < 0.80
            or average_score < 0.85
        ):
            continue
        quality = average_score + minimum_score * 0.20
        if quality > best_quality:
            best_parts = parts
            best_quality = quality

    return best_parts

def _recognize_hp_run(
    glyph_mask: list[list[bool]],
    templates: dict[str, list[Image.Image]],
) -> list[tuple[str, float]]:
    """Recognize one projected run, including several touching digits.

    OwO's pixel font can join adjacent digits into one continuous horizontal run.
    Earlier builds could split only two touching digits, so sequences such as
    ``444`` or ``744`` were treated as one glyph and the HP reader fell back to
    its default value. This version scores dynamic 2–6 digit segmentations.
    """
    glyph = _normalize_glyph(glyph_mask)
    if glyph is None:
        return []

    punctuation_parts = _recognize_hp_punctuation_run(glyph_mask, templates)
    if punctuation_parts is not None:
        return punctuation_parts

    single_char, single_score = _best_glyph_match(glyph, templates)
    width = len(glyph_mask[0]) if glyph_mask else 0

    # Normal OwO digits are roughly 3–8 pixels wide. Runs wider than eight
    # columns may contain multiple touching digits and need segmentation.
    if width <= 8:
        return [(single_char, single_score)] if single_char is not None else []

    digit_chars = set("0123456789")
    min_segment_width = 3
    max_segment_width = 10
    max_digits = min(6, width // min_segment_width)
    expected_digits = max(2, min(max_digits, round(width / 7.5)))

    segment_cache: dict[tuple[int, int], tuple[str, float] | None] = {}

    def match_segment(left: int, right: int) -> tuple[str, float] | None:
        key = (left, right)
        if key in segment_cache:
            return segment_cache[key]

        segment_mask = [row[left:right] for row in glyph_mask]
        segment_glyph = _normalize_glyph(segment_mask)
        if segment_glyph is None:
            segment_cache[key] = None
            return None

        char, score = _best_glyph_match(
            segment_glyph,
            templates,
            digit_chars,
        )
        result = (char, score) if char is not None else None
        segment_cache[key] = result
        return result

    best_parts: list[tuple[str, float]] | None = None
    best_quality = -1.0

    # Dynamic programming keeps the search bounded even for four or more touching
    # digits. Each state stores the strongest segmentation from this column.
    for digit_count in range(2, max_digits + 1):
        memo: dict[tuple[int, int], tuple[list[tuple[str, float]], float] | None] = {}

        def solve(
            position: int,
            remaining: int,
        ) -> tuple[list[tuple[str, float]], float] | None:
            key = (position, remaining)
            if key in memo:
                return memo[key]

            columns_left = width - position
            if (
                columns_left < remaining * min_segment_width
                or columns_left > remaining * max_segment_width
            ):
                memo[key] = None
                return None

            if remaining == 1:
                matched = match_segment(position, width)
                if matched is None:
                    memo[key] = None
                    return None
                char, score = matched
                memo[key] = ([(char, score)], score)
                return memo[key]

            best: tuple[list[tuple[str, float]], float] | None = None
            minimum_end = position + min_segment_width
            maximum_end = min(
                position + max_segment_width,
                width - (remaining - 1) * min_segment_width,
            )
            for end_at in range(minimum_end, maximum_end + 1):
                matched = match_segment(position, end_at)
                if matched is None:
                    continue
                char, score = matched
                tail = solve(end_at, remaining - 1)
                if tail is None:
                    continue
                tail_parts, tail_score = tail
                total_score = score + tail_score
                if best is None or total_score > best[1]:
                    best = ([(char, score), *tail_parts], total_score)

            memo[key] = best
            return best

        candidate = solve(0, digit_count)
        if candidate is None:
            continue

        parts, total_score = candidate
        scores = [score for _, score in parts]
        average_score = total_score / digit_count
        minimum_score = min(scores)

        # Prefer convincing glyph matches and a digit count that agrees with the
        # physical width of the run. The width prior prevents a 23-pixel ``444``
        # run from being over-segmented into four weak digits.
        quality = (
            average_score
            + minimum_score * 0.20
            - abs(digit_count - expected_digits) * 0.04
            - abs((width / digit_count) - 7.5) * 0.01
        )
        if minimum_score >= 0.50 and average_score >= 0.58 and quality > best_quality:
            best_parts = parts
            best_quality = quality

    if best_parts is not None:
        return best_parts

    return [(single_char, single_score)] if single_char is not None else []


def read_hp_from_image_bytes(image_bytes, templates):
    """Compatibility interface for consumers needing only current HP."""
    pair, score = read_hp_pair(image_bytes, templates)
    return (pair[0] if pair else None), score


def read_hp_pair(image_bytes, templates) -> tuple[tuple[str, int] | None, float]:
    """Read both sides using the original glyph confidence and range checks."""
    if not templates:
        return None, 0.0
    try:
        source = Image.open(io.BytesIO(image_bytes))
        if source.width > 4096 or source.height > 2048:
            return None, 0.0
        image = source.convert("RGB")
    except (OSError, Image.DecompressionBombError):
        return None, 0.0

    # OwO's HP text lives in the lower bar. Scale coordinates for equivalent sizes.
    width, height = image.size
    if width < 250 or height < 70:
        return None, 0.0
    y1, y2 = round(height * 118/140), round(height * 136/140)
    x1, x2 = round(width * 0.25), round(width * 0.75)
    crop = image.crop((x1, y1, x2, y2))
    pixels = crop.load()
    mask = [[False] * crop.width for _ in range(crop.height)]
    for y in range(crop.height):
        for x in range(crop.width):
            r, g, b = pixels[x, y]
            mask[y][x] = r > 175 and g > 175 and b > 175 and max(r, g, b) - min(r, g, b) < 45

    projection = [sum(mask[y][x] for y in range(crop.height)) for x in range(crop.width)]
    runs: list[tuple[int, int]] = []
    start = None
    for x, count in enumerate(projection):
        if count and start is None:
            start = x
        if start is not None and (count == 0 or x == crop.width - 1):
            end = x - 1 if count == 0 else x
            runs.append((start, end)); start = None

    chars: list[str] = []
    scores: list[float] = []
    for left, right in runs:
        glyph_mask = [row[left:right+1] for row in mask]
        for char, score in _recognize_hp_run(glyph_mask, templates):
            chars.append(char)
            scores.append(score)

    text = "".join(chars)
    match = re.fullmatch(r"([0-9][0-9,]*)/([0-9][0-9,]*)", text)
    confidence = sum(scores) / len(scores) if scores else 0.0
    minimum_score = min(scores) if scores else 0.0

    # A high average must not hide one severely misread glyph.
    if not match or confidence < 0.65 or minimum_score < 0.50:
        return None, confidence

    current = match.group(1).replace(",", "")
    maximum = match.group(2).replace(",", "")

    # HP values never contain unnecessary leading zeroes. Rejecting them prevents
    # a weak merged-glyph guess such as ``0589`` from entering the final command.
    if (current.startswith("0") and current != "0") or maximum.startswith("0"):
        return None, confidence

    try:
        if int(current) < 0 or int(maximum) <= 0 or int(current) > int(maximum):
            return None, confidence
    except ValueError:
        return None, confidence
    return (current, int(maximum)), confidence


def is_guild_boss_status(data: dict[str, Any]) -> bool:
    """Recognize OwO's leaderboard status card, not mail or inventory pages."""
    text = re.sub(r"\s+", " ", extract_all_text_from_raw(data)).lower()
    if "lvl " in text or "top 10 damage dealt" not in text:
        return False
    return (
        is_active_boss_summary_text(text)
        or ("guild boss" in text and "fight" in text)
        or detect_boss_outcome(text) is not None
    )


def extract_discord_timestamps(data: dict[str, Any]) -> list[int]:
    """Return every Discord timestamp embedded in an OwO status message."""
    text = extract_all_text_from_raw(data)
    return [int(value) for value in re.findall(r"<t:(\d{9,12})(?::[A-Za-z])?>", text)]


def extract_future_boss_expiry(data: dict[str, Any], now: int | None = None) -> int | None:
    """Return the active boss's future escape timestamp when OwO exposes one."""
    now = now or int(time.time())
    future = [value for value in extract_discord_timestamps(data) if value > now]
    # The status card normally contains one future expiry. If it ever contains
    # more than one, the latest future timestamp is the safest expiry candidate.
    return max(future) if future else None


def is_explicit_active_boss_status(
    data: dict[str, Any],
    now: int | None = None,
) -> bool:
    """Require both the active-card markers and an unexpired escape time."""
    return bool(
        is_active_boss_summary_text(extract_all_text_from_raw(data))
        and extract_future_boss_expiry(data, now) is not None
    )


def should_reactivate_completed_boss(
    config: dict[str, Any],
    data: dict[str, Any],
    message_id: int,
    now: int | None = None,
) -> bool:
    """An edit to a pre-outcome card cannot disprove a completed encounter."""
    last_source_message_id = int(config.get("last_source_message_id") or 0)
    # Multiple status cards exist for one boss. A higher snowflake than the
    # winning card can still predate the kill. Never use the edit timestamp.
    completed_at = int(config.get("last_outcome_event_time") or config.get("last_detected_at") or 0)
    if completed_at and int(discord.utils.snowflake_time(message_id).timestamp()) <= completed_at:
        return False
    return bool(
        message_id > last_source_message_id
        and is_explicit_active_boss_status(data, now)
    )


def active_boss_message_ids(config: dict[str, Any]) -> list[int]:
    """Return every official active-card ID recorded for the current boss."""
    values: list[int] = []
    raw_values = config.get("active_boss_message_ids")
    if isinstance(raw_values, list):
        for raw_value in raw_values:
            try:
                message_id = int(raw_value or 0)
            except (TypeError, ValueError):
                continue
            if message_id and message_id not in values:
                values.append(message_id)

    # Backward compatibility for production state written before v0.14.6.
    try:
        current_id = int(config.get("active_boss_message_id") or 0)
    except (TypeError, ValueError):
        current_id = 0
    if current_id and current_id not in values:
        values.append(current_id)
    return values


def is_authoritative_boss_outcome_source(
    config: dict[str, Any],
    source_message_id: int,
    *,
    outcome_timestamp: int | None = None,
    now: int | None = None,
) -> bool:
    """Bind an outcome to the active boss without trusting stale result copies.

    OwO normally edits an active card in place, but it can also publish the real
    result as a newer replacement message. Known active-card IDs remain
    authoritative. A replacement is accepted only when it is newer than the
    latest active card and carries an explicit Discord timestamp inside the
    currently observed boss lifetime.
    """
    source_message_id = int(source_message_id or 0)
    known_message_ids = active_boss_message_ids(config)
    if source_message_id in known_message_ids:
        return True

    try:
        latest_active_id = int(config.get("active_boss_message_id") or 0)
        first_seen_at = int(config.get("active_boss_first_seen_at") or 0)
        expires_at = int(config.get("active_boss_expires_at") or 0)
        outcome_timestamp = int(outcome_timestamp or 0)
    except (TypeError, ValueError):
        return False

    if (
        not latest_active_id
        or source_message_id <= latest_active_id
        or not first_seen_at
        or not expires_at
        or not outcome_timestamp
        or str(config.get("last_result") or "active") != "active"
    ):
        return False

    now = int(now or time.time())
    return bool(
        first_seen_at - BOSS_OUTCOME_WINDOW_SKEW_SECONDS
        <= outcome_timestamp
        <= expires_at + BOSS_OUTCOME_WINDOW_SKEW_SECONDS
        and now <= expires_at + BOSS_OUTCOME_WINDOW_SKEW_SECONDS
    )


def adjust_boss_report(config: dict[str, Any], cycle: str, outcome: str, delta: int) -> None:
    """Apply a confirmed result or reversal to the event's Pacific day."""
    if cycle == config.get("boss_report_cycle"):
        field = f"boss_report_{outcome}"
        config[field] = max(0, int(config.get(field) or 0) + delta)
        return

    latest = config.get("boss_report_latest")
    pending = config.get("boss_report_pending") or []
    for report in [latest, *pending]:
        if isinstance(report, dict) and report.get("cycle") == cycle:
            report[outcome] = max(0, int(report.get(outcome) or 0) + delta)
    if outcome == "defeated":
        history = config.setdefault("boss_win_history", {})
        if isinstance(latest, dict) and latest.get("cycle") == cycle:
            history[cycle] = latest["defeated"]
        else:
            history[cycle] = max(0, int(history.get(cycle) or 0) + delta)


def repair_false_completed_boss_state(config: dict[str, Any]) -> None:
    """Remove one proven-false outcome and its dedup/report side effects."""
    previous_result = str(config.get("last_result") or "")
    false_outcome = (
        "escaped" if previous_result == "escaped"
        else "defeated" if previous_result in {"defeated", "ready"}
        else None
    )
    event_time = int(config.get("last_outcome_event_time") or 0)

    if false_outcome and event_time:
        event_cycle = current_boss_report_cycle(
            datetime.fromtimestamp(event_time, tz=PACIFIC)
        )
        adjust_boss_report(config, event_cycle, false_outcome, -1)

    for key in (
        "last_boss_key",
        "last_source_message_id",
        "last_outcome_event_time",
        "last_detected_at",
    ):
        config.pop(key, None)
    config["cooldown_end"] = 0
    config["last_result"] = "active"


def extract_relevant_timestamp(data: dict[str, Any], now: int | None = None) -> int | None:
    """Extract OwO's real relative Discord timestamp, falling back to edit/create time."""
    now = now or int(time.time())
    candidates = extract_discord_timestamps(data)
    past = [value for value in candidates if value <= now + 60]
    if past:
        return max(past)
    for key in ("edited_timestamp", "timestamp"):
        value = data.get(key)
        if isinstance(value, str) and value:
            try:
                return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
            except ValueError:
                pass
    return None

def extract_boss_from_raw(data: dict[str, Any]) -> tuple[str, str]:
    """Return (boss title, parser text) from content, embeds, or components-v2."""
    content = str(data.get("content") or "")
    title = _find_boss_title_from_content(content)
    if title:
        return title, content

    for embed in data.get("embeds", []):
        title = _find_boss_title_dict(embed)
        if title:
            description = str(embed.get("description") or "")
            return title, _build_parse_text(title, description)

    component_text = extract_text_from_components(data.get("components", []))
    title = _find_boss_title_from_content(component_text)
    if title:
        return title, component_text

    return "", ""


def extract_hp_from_embed(description: str) -> str:
    """Try to read the HP pool from 'X,XXX / X,XXX' text. Falls back to DEFAULT_HP."""
    m = re.search(r"(\d[\d,]+)\s*/\s*(\d[\d,]+)", description)
    if m:
        max_hp = m.group(2).replace(",","")
        try:
            if int(max_hp) > 0: return max_hp
        except ValueError:
            pass
    return DEFAULT_HP


def split_boss_blocks(text: str) -> list:
    text    = text.strip()
    matches = list(re.finditer(r"##\s*Lvl\s*\d+", text, flags=re.I))
    if not matches: return []
    blocks  = []
    for i, m in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(text)
        blocks.append(text[m.start():end].strip())
    return blocks


# ──────────────────────────────────────────────────────────────
#  EXACT PARSER
# ──────────────────────────────────────────────────────────────

def _exact_number_values(section: str) -> list:
    vals, seen = [], []
    section = re.sub(r"<:[^>]+>"," ",section)
    for pat in [
        r"[-+]?\s*\*\*\s*[-+]?\s*(\d+(?:\.\d+)?)\s*%?\s*\*\*",
        r"\*\*\s*[-+]?\s*(\d+(?:\.\d+)?)\s*%?\s*\*\*",
    ]:
        for m in re.finditer(pat, section):
            sp = m.span()
            if any(not(sp[1]<=s[0] or sp[0]>=s[1]) for s in seen): continue
            vals.append(float(m.group(1))); seen.append(sp)
    return vals


def _extract_exact_weapon_type(header: str) -> str:
    words = header.strip().split()
    while words and words[0] in EXACT_MODIFIER_WORDS: words.pop(0)
    candidate = " ".join(words).strip()
    key = _EXACT_WEAPON_BY_NORM.get(normalize_name(candidate))
    if key: return key
    words2 = [w for w in normalize_name(candidate).split()
              if w not in RARITIES_SET and w not in {x.lower() for x in EXACT_MODIFIER_WORDS}]
    key = _EXACT_WEAPON_BY_NORM.get(" ".join(words2))
    if key: return key
    raise ValueError(f"Unknown exact weapon: {candidate or header}")


def _extract_exact_animal(block: str) -> str:
    compact = " ".join(block.split())
    m = re.search(r"##\s*Lvl\s*(\d+)\s+(.+?)(?=<:|###|-#|\*\*|$)", compact, re.I)
    if not m: raise ValueError("Could not find exact boss level/name.")
    level       = m.group(1)
    title_words = m.group(2).strip().split()
    while title_words and normalize_name(title_words[0]) in RARITIES_SET:
        title_words.pop(0)
    animal = "_".join(normalize_name(" ".join(title_words)).split()) or "unknown"
    return f"{level} {animal}"


def _exact_rarity_from_raw(value:float,low:float,high:float,wear:str)->int:
    raw = 100.0*((value-low)/(high-low)-EXACT_WEAR_MULTIPLIER[wear]+1)
    return max(0,min(100,round(raw)))


def _exact_convert_values(wear,weapon_type,passive_types,w_values,p_values):
    if wear not in EXACT_WEAR_MULTIPLIER: raise ValueError(f"Unknown wear: {wear}")
    weapon_ranges = EXACT_WEAPONS[weapon_type]["values"]
    if len(w_values)!=len(weapon_ranges):
        raise ValueError(f"{weapon_type}: expected {len(weapon_ranges)} stats, got {len(w_values)}.")
    w_rarities=[_exact_rarity_from_raw(float(v),lo,hi,wear) for v,(lo,hi) in zip(w_values,weapon_ranges)]
    p_rarities=[]
    for ptype,values in zip(passive_types,p_values):
        ranges=EXACT_PASSIVES[ptype]["values"]
        if ptype=="Living Hive" and len(values)==1: values=[values[0],round(10-values[0],2)]
        if len(values)!=len(ranges):
            raise ValueError(f"{ptype}: expected {len(ranges)} stats, got {len(values)}.")
        p_rarities.append([_exact_rarity_from_raw(float(v),lo,hi,wear) for v,(lo,hi) in zip(values,ranges)])
    return w_rarities,p_rarities


def _parse_boss_exact(block: str) -> str:
    text=block.strip(); compact=" ".join(text.split())
    wear_m=re.search(r"\*\*Wear:\*\*\s*`?(\w+)`?",compact,re.I)
    if not wear_m: raise ValueError("Exact parser could not find Wear.")
    wear=wear_m.group(1).upper()
    animal=_extract_exact_animal(text)
    header_m=re.search(
        r"###\s*(.*?)(?=\*\*Quality:\*\*|\*\*Wear:\*\*|\*\*Type:\*\*"
        r"|\*\*Weapon Cost:\*\*|###\s+__Description__|$)",compact,re.I)
    if not header_m: raise ValueError("Exact parser could not find weapon header.")
    weapon_type=_extract_exact_weapon_type(header_m.group(1))
    all_title_blocks=list(re.finditer(r"\*\*__(.*?)__\*\*",compact))
    real_passive_blocks=[
        (m,_EXACT_PASSIVE_BY_NORM[normalize_name(m.group(1).strip())])
        for m in all_title_blocks if normalize_name(m.group(1).strip()) in _EXACT_PASSIVE_BY_NORM
    ]
    first_passive=real_passive_blocks[0][0] if real_passive_blocks else None
    weapon_section=compact[:first_passive.start()] if first_passive else compact
    wp_cost=None
    if weapon_type not in {"Orb of Potency","Rune of the Forgotten"}:
        wp_m=re.search(r"\*\*Weapon Cost:\*\*\s*(\d+(?:\.\d+)?)",weapon_section,re.I)
        if not wp_m: raise ValueError(f"Exact parser could not find Weapon Cost for {weapon_type}.")
        wp_cost=float(wp_m.group(1))
    weapon_values=_exact_number_values(weapon_section)
    q_m=re.search(r"\*\*Quality:\*\*.*?(\d+(?:\.\d+)?)%",weapon_section,re.I)
    if q_m and weapon_values and abs(weapon_values[0]-float(q_m.group(1)))<0.0001:
        weapon_values.pop(0)
    # Bleeding Gaze now follows the same blueprint ordering as every other
    # normal weapon: displayed weapon values first, Weapon Cost last.
    if weapon_type=="Orb of Potency": w_values=[]
    elif weapon_type=="Rune of the Forgotten": w_values=weapon_values
    else: w_values=weapon_values+[wp_cost]
    passive_types,passive_values=[],[]
    for idx,(m,ptype) in enumerate(real_passive_blocks):
        start=m.end()
        end=real_passive_blocks[idx+1][0].start() if idx+1<len(real_passive_blocks) else len(compact)
        passive_types.append(ptype); passive_values.append(_exact_number_values(compact[start:end]))
    w_rarities,p_rarities=_exact_convert_values(wear,weapon_type,passive_types,w_values,passive_values)
    parts=[animal.lower(), wear.lower(), EXACT_WEAPONS[weapon_type]["alias"]]
    if w_rarities: parts.append(",".join(map(str,w_rarities)))
    for ptype,rvals in zip(passive_types,p_rarities):
        parts.append(EXACT_PASSIVES[ptype]["alias"])
        if rvals: parts.append(",".join(map(str,rvals)))
    return " ".join(p for p in parts if p).strip()


def _parse_boss_fallback(block: str) -> dict:
    compact=" ".join(block.split()); warnings=[]
    header=re.search(r"##\s*Lvl\s*(\d+)\s+\w+\s+(.+?)(?=<:|###|-#|\*\*|$)",compact,re.I)
    if not header: raise ValueError("Could not find boss level/name.")
    level=header.group(1); animal=header.group(2).strip().lower()
    wm=re.search(r"###\s+(?!__Description__)(.+?)(?=\*\*Quality:\*\*|\*\*Wear:\*\*|\*\*Type:\*\*|\*\*Kills:\*\*|###\s+__Description__|$)",compact,re.I)
    if not wm: raise ValueError(f"Could not find weapon for Lvl {level} {animal}.")
    weapon,warn=clean_weapon_name(wm.group(1))
    if warn: warnings.append(warn)
    wear_m=re.search(r"\*\*Wear:\*\*\s*`?(\w+)`?",compact,re.I)
    wear_str=wear_m.group(1).lower() if wear_m else "worn"
    qm=re.search(r"\*\*Quality:\*\*.*?([\d.]+)%",compact,re.I)
    quality=float(qm.group(1)) if qm else 55.0
    passives=[PASSIVE_MAP[normalize_name(t)] for t in re.findall(r"\*\*__([^_]+)__\*\*",compact)
              if normalize_name(t) in PASSIVE_MAP]
    passive_text=" "+" ".join(passives) if passives else ""
    return {"part":f"{level} {animal} {wear_str} {weapon}{passive_text}","quality":quality,"warnings":warnings}


def parse_boss(block: str) -> dict:
    try:
        return {"part":_parse_boss_exact(block),"quality":55.0,"warnings":[],"exact":True}
    except Exception as e:
        fallback=_parse_boss_fallback(block)
        fallback["exact"]=False
        fallback.setdefault("warnings",[]).append("Exact parser fallback: "+str(e))
        return fallback


HP_RETRY = "Could not verify all three HP pairs. Reopen `owo boss i` and check all three pages."


def build_command(boss_results: list, hp_values: list, maxima=None) -> tuple:
    all_exact=all(b.get("exact") for b in boss_results)
    command=("neon b myself vs "+", ".join(b["part"] for b in boss_results)
             +" -hp "+" ".join(hp_values)+" -m")
    if not all_exact:
        qe=max(0,min(100,round(sum(b["quality"] for b in boss_results)/len(boss_results))))
        command+=f" -qe{qe}"
    current, limits = command_hp(command, maxima)
    if not all(limits):
        raise ValueError(HP_RETRY)
    return replace_command_hp(command, current, limits), [w for b in boss_results for w in b.get("warnings",[])]



# ──────────────────────────────────────────────────────────────
# AUTO-READ SESSION
# ──────────────────────────────────────────────────────────────


def format_blueprint(command, maxima=None, unknown=None):
    try:
        current, limits = command_hp(command, maxima)
        if not unknown and all(limits):
            return f"`{replace_command_hp(command, current, limits)}`"
    except (TypeError, ValueError):
        pass
    return HP_RETRY


class BossSession:
    def __init__(self, user_id: int, channel_id: int):
        self.user_id = user_id
        self.channel_id = channel_id
        self.owo_message_id: int | None = None
        # Store each boss by OwO's own page number, never by click/read order.
        self.page_texts: dict[int, str] = {}
        self.hp_by_page: dict[int, str] = {}
        self.hp_confidence_by_page: dict[int, float] = {}
        self.max_by_page = {}
        self.page_versions = {}
        self.hp_versions = {}
        self.expiry = 0
        self.trigger_id = 0
        self.titles = {}
        self.started_ms = int(time.time() * 1000)
        self.page_signatures = {}
        self.created_at = time.monotonic()

    @property
    def step(self) -> int:
        return len(self.page_texts)

    @property
    def expired(self) -> bool:
        return time.monotonic() - self.created_at > SESSION_TIMEOUT_SECONDS


# One active OwO inventory reader per channel. A new valid trigger replaces an old one.
active_sessions: dict[int, BossSession] = {}
STEP_EMOJI = {1: "1️⃣", 2: "2️⃣", 3: "3️⃣"}


class BossDecisionView(discord.ui.View):
    """Buttons for the current guild-boss hit/skip decision."""

    def __init__(self, cog: "BossGenerator", guild_id: int) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.guild_id = guild_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild_id:
            await interaction.response.send_message(
                "This boss decision belongs to another server.", ephemeral=True
            )
            return False
        if not self.cog.member_can_set_boss_decision(interaction.user, self.guild_id):
            await interaction.response.send_message(
                "You need the configured boss-decision role or **Manage Server** to set hit/skip.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Hit", emoji="⚔️", style=discord.ButtonStyle.success)
    async def hit(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.cog.set_boss_decision_from_interaction(interaction, "hit")

    @discord.ui.button(label="Skip", style=discord.ButtonStyle.secondary)
    async def skip(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.cog.set_boss_decision_from_interaction(interaction, "skip")


async def process_boss_page(
    cog: "BossGenerator",
    channel_id: int,
    message_id: int,
    boss_title: str,
    description: str,
    page_number: int | None,
    detected_hp: tuple[str, int] | None = None,
    hp_confidence: float = 0.0,
    version_ms: int = 0,
) -> None:
    session = active_sessions.get(channel_id)
    if session is None:
        return
    if session.expired:
        active_sessions.pop(channel_id, None)
        return

    if session.owo_message_id is None:
        session.owo_message_id = message_id
    elif session.owo_message_id != message_id:
        return

    # Do not fall back to arrival order. Without OwO's page counter, ordering the
    # generated command would be unsafe, so wait for another message update instead.
    if page_number not in (1, 2, 3):
        logger.warning("Could not read page position for %r; ignored", boss_title)
        return

    parse_text = _build_parse_text(boss_title, description)
    if session.page_versions.get(page_number, 0) > version_ms:
        return
    session.page_versions[page_number] = version_ms
    pair = detected_hp if hp_confidence >= 0.65 else None
    if pair is None:
        match = re.search(r"\b([\d,]+)\s*/\s*([\d,]{3,})\b", description)
        if match:
            left, right = (s.replace(",", "") for s in match.groups())
            if left.isdigit() and right.isdigit() and 0 <= int(left) <= int(right) and int(right):
                pair = (left, int(right))
    maximum = session.max_by_page.get(page_number)
    if pair and (maximum is None or maximum == pair[1]):
        session.hp_by_page[page_number], session.max_by_page[page_number] = pair
        session.hp_confidence_by_page[page_number] = hp_confidence
        session.hp_versions[page_number] = version_ms
    signature = (parse_text, session.hp_by_page.get(page_number))

    # Repeated gateway edit events and revisiting a page are common. Ignore the
    # page only when the exact same content is already stored in that slot.
    if session.page_signatures.get(page_number) == signature:
        return

    is_new_page = page_number not in session.page_texts
    session.page_texts[page_number] = parse_text
    session.titles[str(page_number)] = boss_title.casefold()
    session.page_signatures[page_number] = signature

    action = "captured" if is_new_page else "updated"
    logger.info(
        "Boss page %s: page %s/3, %s (%s/3 unique pages)",
        action, page_number, boss_title, session.step,
    )

    channel = cog.bot.get_channel(channel_id)
    if channel is None:
        return

    # React with the actual OwO page number, not the order in which it was clicked.
    if is_new_page:
        try:
            await channel.get_partial_message(message_id).add_reaction(
                STEP_EMOJI[page_number]
            )
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not add boss-page reaction: %s", exc)

    if all(page in session.page_texts for page in (1, 2, 3)):
        await cog.finish_generator(channel, session)


# ──────────────────────────────────────────────────────────────
# COG
# ──────────────────────────────────────────────────────────────


BOSS_BOARD_OPTIONS = (
    ("daily", "Global · Bosses defeated today"),
    ("lifetime", "Global · Lifetime defeats"),
    ("server", "This server · Daily top hitters"),
    ("server_all", "This server · All-time one-ticket hits"),
    ("hit_day", "Global · Daily one-ticket hits"),
    ("hit_all", "Global · All-time one-ticket hits"),
)
BOSS_BOARD_PAGE_SIZE = 20
SINGLE_PAGE_HIT_BOARDS = {"hit_day", "hit_all"}


def boss_board_name(guild: discord.Guild) -> str:
    return discord.utils.escape_markdown(guild.name.replace("\n", " ")[:60])


class BossLeaderboardControl(
    discord.ui.DynamicItem,
    template=r"bossboard:v1:(?P<owner>\d{1,22}):(?P<today>[01]):"
             r"(?P<board>daily|lifetime|server|server_all|hit_day|hit_all):(?P<page>\d{1,8}):"
             r"(?P<action>select|prev|next|label)",
):
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(item)

    async def callback(self, interaction: discord.Interaction) -> None:
        match = self.template.fullmatch(self.custom_id)
        assert match is not None
        if interaction.user.id != int(match["owner"]):
            await interaction.response.send_message("Run `h top` to open your own menu.", ephemeral=True)
            return
        await interaction.response.defer()
        cog = interaction.client.get_cog("BossGenerator")
        if cog is None or interaction.guild_id is None:
            await interaction.followup.send("The leaderboard is restarting. Try `h top` again shortly.", ephemeral=True)
            return
        action, board, page = match["action"], match["board"], int(match["page"])
        if action == "select":
            values = (interaction.data or {}).get("values") or ()
            board, page = values[0] if values else board, 0
            if board not in dict(BOSS_BOARD_OPTIONS):
                return
        elif action != "label":
            page = max(0, page + (1 if action == "next" else -1))
        else:
            return
        try:
            view = BossLeaderboardView(cog, interaction.guild_id, int(match["owner"]), match["today"] == "1", board)
            await interaction.edit_original_response(
                embed=await view.render(page), view=view, allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception:
            logger.exception("Could not render boss leaderboard %s for guild %s", board, interaction.guild_id)
            await interaction.followup.send("I couldn't load that leaderboard. Please try again.", ephemeral=True)


class BossLeaderboardView(discord.ui.View):
    def __init__(self, cog: "BossGenerator", guild_id: int, owner_id: int, today: bool, board: str = "daily"):
        super().__init__(timeout=None)
        self.cog, self.guild_id, self.owner_id = cog, guild_id, owner_id
        self.today, self.board = today, board
        self.picker = discord.ui.Select(
            custom_id=self.control_id("select", 0),
            placeholder="Choose a leaderboard",
            options=[
                discord.SelectOption(label=("Global · Daily defeats" if key == "daily" else label),
                                     value=key, default=key == board)
                for key, label in BOSS_BOARD_OPTIONS
            ],
        )
        self.add_item(BossLeaderboardControl(self.picker, row=0))
        self.previous = discord.ui.Button(label="Previous", emoji="◀️", custom_id=self.control_id("prev", 0))
        self.next = discord.ui.Button(label="Next", emoji="▶️", custom_id=self.control_id("next", 0))
        self.page_number = discord.ui.Button(label="1/1", disabled=True, custom_id=self.control_id("label", 0))
        if board not in SINGLE_PAGE_HIT_BOARDS:
            self.add_item(BossLeaderboardControl(self.previous, row=1))
            self.add_item(BossLeaderboardControl(self.page_number, row=1))
            self.add_item(BossLeaderboardControl(self.next, row=1))
        self.set_page_controls(0, 1)

    def control_id(self, action: str, page: int) -> str:
        return f"bossboard:v1:{self.owner_id}:{int(self.today)}:{self.board}:{page}:{action}"

    def set_page_controls(self, page: int, pages: int) -> None:
        self.page = page
        self.previous.custom_id = self.control_id("prev", page)
        self.next.custom_id = self.control_id("next", page)
        self.previous.disabled = page == 0
        self.next.disabled = page + 1 >= pages
        self.page_number.label = f"{page + 1}/{pages}"

    async def render(self, page: int = 0) -> discord.Embed:
        embed, page, pages = await self.cog.build_boss_leaderboard(
            self.guild_id, self.board, self.today, page=page,
        )
        self.set_page_controls(page, pages)
        return embed


class BossGenerator(BossLockMixin, commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.cooldown_config = load_cooldown_config()
        self.cooldown_tasks: dict[int, asyncio.Task] = {}
        self.processed_outcome_messages: set[tuple[int, int]] = set()
        self.guild_boss_watch_tasks: dict[int, asyncio.Task] = {}
        self.guild_boss_fetch_locks: dict[int, asyncio.Lock] = {}
        self.guild_boss_message_cache: dict[
            tuple[int, int], tuple[float, str, dict[str, Any] | None]
        ] = {}
        self.guild_boss_outcome_locks: dict[int, asyncio.Lock] = {}
        self.boss_hp_refresh_locks: dict[int, asyncio.Lock] = {}
        self.battle_log_hp_cache: dict[str, tuple[float, BattleLogHP | None]] = {}
        self.http_session: aiohttp.ClientSession | None = None
        self.hp_templates = load_hp_templates()
        self.media = BossMedia()
        self._moderation_slots = asyncio.Semaphore(4)
        self._history_slots = asyncio.Semaphore(3)
        self._recovery_tasks = set()
        self._rule_mutex = asyncio.Lock()
        self._rule_check = {}
        self._notice_mutex = [asyncio.Lock() for _ in range(64)]
        self._notice_retry = {}
        self._lock_task = None
        self._guild_media = [asyncio.Semaphore(3) for _ in range(128)]
        self._card_locks = [asyncio.Lock() for _ in range(64)]
        self.boss_sticky_refresh_tasks: dict[int, asyncio.Task[None]] = {}
        self.boss_report_task: asyncio.Task[None] | None = None
        self.boss_hp_reconcile_task: asyncio.Task[None] | None = None
        self._restored = False

    def ui_emoji(self, name: str, fallback: str) -> str:
        return ui_emoji_text(self.bot, name, fallback)


    def _configured_role_ids(
        self,
        config: dict[str, Any],
        list_key: str,
        legacy_key: str,
    ) -> list[int]:
        """Return unique configured role IDs, preserving older single-role keys."""
        values: list[int] = []
        raw_list = config.get(list_key)
        if isinstance(raw_list, list):
            candidates = raw_list
        elif raw_list:
            candidates = [raw_list]
        else:
            candidates = []
        for value in candidates:
            try:
                role_id = int(value)
            except (TypeError, ValueError):
                continue
            if role_id and role_id not in values:
                values.append(role_id)
        try:
            legacy_id = int(config.get(legacy_key) or 0)
        except (TypeError, ValueError):
            legacy_id = 0
        if legacy_id and legacy_id not in values:
            values.append(legacy_id)
        return values

    def decision_role_ids(self, guild_id: int) -> list[int]:
        config = self.cooldown_config.get(str(guild_id), {})
        return self._configured_role_ids(config, "decision_role_ids", "decision_role_id")

    def fighter_role_ids(self, guild_id: int) -> list[int]:
        config = self.cooldown_config.get(str(guild_id), {})
        return self._configured_role_ids(config, "fighter_role_ids", "fighter_role_id")

    @staticmethod
    def role_mentions(role_ids: list[int]) -> str:
        return " ".join(f"<@&{role_id}>" for role_id in role_ids if role_id)

    def member_can_set_boss_decision(
        self,
        member: discord.abc.User | discord.Member,
        guild_id: int,
    ) -> bool:
        permissions = getattr(member, "guild_permissions", None)
        if permissions and (
            getattr(permissions, "manage_guild", False)
            or getattr(permissions, "administrator", False)
        ):
            return True
        allowed_role_ids = set(self.decision_role_ids(guild_id))
        if not allowed_role_ids:
            return False
        return any(
            int(getattr(role, "id", 0) or 0) in allowed_role_ids
            for role in getattr(member, "roles", [])
        )

    @app_commands.command(
        name="boss-decision-role",
        description="Add a role allowed to mark guild bosses as hit or skip.",
    )
    @app_commands.describe(role="Role allowed to use boss hit/skip and sticky controls. Leave empty to clear all.")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def boss_decision_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role | None = None,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "❌ This command only works inside a server.", ephemeral=True
            )
            return
        config = self.cooldown_config.setdefault(str(interaction.guild_id), {})
        if role is None:
            config.pop("decision_role_id", None)
            config.pop("decision_role_ids", None)
            await self.persist_config()
            await interaction.response.send_message(
                "✅ Cleared all boss-decision roles. Controls are now limited to members with **Manage Server**.",
                ephemeral=True,
            )
            return
        if role.is_default():
            await interaction.response.send_message(
                "❌ Choose a normal role, not @everyone.", ephemeral=True
            )
            return
        role_ids = self._configured_role_ids(config, "decision_role_ids", "decision_role_id")
        if role.id not in role_ids:
            role_ids.append(role.id)
        config["decision_role_ids"] = role_ids
        config.pop("decision_role_id", None)
        await self.persist_config()
        await interaction.response.send_message(
            f"✅ Added {role.mention} as a boss-decision role. Current roles: {self.role_mentions(role_ids)}.\n"
            "Run this command again with another role to add more. Leave `role` empty to clear all.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions(roles=False),
        )

    @app_commands.command(
        name="boss-fighter-role",
        description="Add a role pinged when helpers mark a guild boss as HIT.",
    )
    @app_commands.describe(role="Role to ping once when a boss is marked HIT. Leave empty to clear all.")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def boss_fighter_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role | None = None,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "❌ This command only works inside a server.", ephemeral=True
            )
            return
        config = self.cooldown_config.setdefault(str(interaction.guild_id), {})
        if role is None:
            config.pop("fighter_role_id", None)
            config.pop("fighter_role_ids", None)
            config.pop("fighter_role_pinged_boss_key", None)
            config.pop("fighter_roles_pinged_boss_key", None)
            await self.persist_config()
            await interaction.response.send_message(
                "✅ Cleared all fighter ping roles. No role will be pinged when a boss is marked **HIT**.",
                ephemeral=True,
            )
            return
        if role.is_default():
            await interaction.response.send_message(
                "❌ Choose a normal role, not @everyone.", ephemeral=True
            )
            return
        role_ids = self._configured_role_ids(config, "fighter_role_ids", "fighter_role_id")
        if role.id not in role_ids:
            role_ids.append(role.id)
        config["fighter_role_ids"] = role_ids
        config.pop("fighter_role_id", None)
        config.pop("fighter_role_pinged_boss_key", None)
        config.pop("fighter_roles_pinged_boss_key", None)
        await self.persist_config()
        mention_warning = ""
        alert_channel = interaction.guild.get_channel(int(config.get("channel_id") or 0))
        bot_member = interaction.guild.me
        can_mention_all_roles = bool(
            isinstance(alert_channel, discord.TextChannel)
            and bot_member is not None
            and alert_channel.permissions_for(bot_member).mention_everyone
        )
        if not role.mentionable and not can_mention_all_roles:
            mention_warning = (
                "\n⚠️ This role is not mentionable. Make it mentionable or grant the bot "
                "**Mention @everyone, @here, and All Roles** in the boss-alert channel "
                "so members receive a real notification."
            )
        await interaction.response.send_message(
            f"✅ Added {role.mention} as a fighter ping role. Current roles: {self.role_mentions(role_ids)}.\n"
            "Run this command again with another role to add more. Leave `role` empty to clear all."
            f"{mention_warning}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions(roles=False),
        )

    async def handle_boss_decision_message(self, message: discord.Message, decision: str) -> None:
        guild = message.guild
        if guild is None:
            return
        config = self.cooldown_config.get(str(guild.id), {})
        channel_id = int(config.get("channel_id") or 0)
        if not channel_id:
            await safe_reply(
                message,
                "⚠️ Boss alerts are not configured yet. A server manager can use `/boss-cooldown-channel` first.",
                mention_author=False,
            )
            return
        if channel_id != message.channel.id:
            channel = guild.get_channel(channel_id)
            where = channel.mention if isinstance(channel, discord.TextChannel) else "the configured boss alert channel"
            await safe_reply(message, f"Use boss hit/skip controls in {where}.", mention_author=False)
            return
        if not self.member_can_set_boss_decision(message.author, guild.id):
            roles = self.decision_role_ids(guild.id)
            role_text = f"one of {self.role_mentions(roles)} or " if roles else ""
            await safe_reply(
                message,
                f"You need {role_text}**Manage Server** to set the boss hit/skip decision.",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return
        notice = await self.set_boss_decision(guild.id, decision, message.author.id)
        await safe_reply(message, notice, mention_author=False, delete_after=20)

    async def handle_boss_sticky_command(self, message: discord.Message, action: str) -> None:
        guild = message.guild
        if guild is None:
            return
        helper_prefix = await get_guild_helper_prefix(guild.id)
        config = self.cooldown_config.setdefault(str(guild.id), {})
        if locked(config):
            await safe_reply(message, "Unlock this boss before changing the sticky.", mention_author=False)
            return
        channel_id = int(config.get("channel_id") or 0)
        if not channel_id:
            await safe_reply(
                message,
                "⚠️ Boss alerts are not configured yet. A server manager can use `/boss-cooldown-channel` first.",
                mention_author=False,
            )
            return
        if channel_id != message.channel.id:
            channel = guild.get_channel(channel_id)
            where = channel.mention if isinstance(channel, discord.TextChannel) else "the configured boss alert channel"
            await safe_reply(message, f"Use sticky controls in {where}.", mention_author=False)
            return
        if not self.member_can_set_boss_decision(message.author, guild.id):
            roles = self.decision_role_ids(guild.id)
            role_text = f"one of {self.role_mentions(roles)} or " if roles else ""
            await safe_reply(
                message,
                f"You need {role_text}**Manage Server** to control boss stickies.",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        if action == "clear":
            await self.clear_boss_decision_message(guild.id)
            await safe_reply(message, "✅ Boss sticky cleared.", mention_author=False, delete_after=20)
            return

        if action == "off":
            config["decision_sticky_disabled"] = True
            await self.persist_config()
            await self.clear_boss_decision_message(guild.id, preserve_disabled=True)
            await safe_reply(message, "✅ Boss stickies are now **off** for this server.", mention_author=False, delete_after=20)
            return

        if action == "on":
            config.pop("decision_sticky_disabled", None)
            await self.persist_config()
            await safe_reply(message, "✅ Boss stickies are now **on** for this server.", mention_author=False, delete_after=20)
            return

        if action != "set":
            return

        if locked(config) or not self.boss_sticky_enabled(config):
            await safe_reply(
                message,
                f"Boss stickies are off. Use "
                f"`{helper_command(helper_prefix, 'sticky on')}` first.",
                mention_author=False,
            )
            return
        if message.reference is None or message.reference.message_id is None:
            await safe_reply(
                message,
                f"Reply to the note/message you want to keep sticky, then send "
                f"`{helper_command(helper_prefix, 'sticky')}`.",
                mention_author=False,
            )
            return
        try:
            referenced = await message.channel.fetch_message(int(message.reference.message_id))
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            await safe_reply(message, "I could not read the replied message.", mention_author=False)
            return

        note = (referenced.content or "").strip()
        if not note and referenced.embeds:
            parts: list[str] = []
            for embed in referenced.embeds[:2]:
                if embed.title:
                    parts.append(str(embed.title))
                if embed.description:
                    parts.append(str(embed.description))
                for field in embed.fields[:3]:
                    parts.append(f"{field.name}: {field.value}")
            note = "\n".join(part.strip() for part in parts if part and part.strip())
        if not note:
            await safe_reply(message, "That message does not have readable text to stick.", mention_author=False)
            return
        unknown_variables = unresolved_guide_variables(note)
        note = truncate_rendered_text(render_guide_markdown(self.bot, note), 1800)

        config["sticky_custom_text"] = note
        config["boss_decision"] = "custom"
        config["boss_decision_by"] = message.author.id
        config["boss_decision_at"] = int(time.time())
        await self.persist_config()
        await self.upsert_boss_decision_message(guild.id, force_repost=True)
        confirmation = "✅ Custom sticky note saved."
        if unknown_variables:
            shown = ", ".join(f"`{{{name}}}`" for name in unknown_variables[:5])
            extra = len(unknown_variables) - 5
            suffix = f" and {extra} more" if extra > 0 else ""
            confirmation += f" ⚠️ Unknown emoji variables stayed as text: {shown}{suffix}."
        await safe_reply(message, confirmation, mention_author=False, delete_after=20)

    async def set_boss_decision_from_interaction(
        self,
        interaction: discord.Interaction,
        decision: str,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("This only works in a server.", ephemeral=True)
            return
        notice = await self.set_boss_decision(interaction.guild_id, decision, interaction.user.id)
        if interaction.response.is_done():
            await interaction.followup.send(notice, ephemeral=True)
        else:
            await interaction.response.send_message(notice, ephemeral=True)

    def random_server_emoji(self, guild_id: int) -> str:
        """Choose one usable custom emoji from the current server, if available."""
        guild = self.bot.get_guild(guild_id)
        if guild is None:
            return ""
        usable: list[discord.Emoji] = []
        for emoji in guild.emojis:
            if not emoji.available:
                continue
            try:
                if not emoji.is_usable():
                    continue
            except (AttributeError, RuntimeError):
                continue
            usable.append(emoji)
        return str(random.SystemRandom().choice(usable)) if usable else ""

    async def set_boss_decision(self, guild_id: int, decision: str, user_id: int) -> str:
        if decision not in {"hit", "skip"}:
            return "Unknown boss decision."
        config = self.cooldown_config.setdefault(str(guild_id), {})
        if locked(config):
            return "This boss is locked. Unlock it before changing Hit/Skip."
        if not config.get("active_boss_message_id"):
            return "There is no active guild boss to mark right now."
        now = int(time.time())
        config["boss_decision"] = decision
        config["boss_decision_by"] = user_id
        config["boss_decision_at"] = now
        config.pop("sticky_custom_text", None)
        decision_emoji = self.random_server_emoji(guild_id)
        emoji_key = "boss_hit_emoji" if decision == "hit" else "boss_skip_emoji"
        other_emoji_key = "boss_skip_emoji" if decision == "hit" else "boss_hit_emoji"
        if decision_emoji:
            config[emoji_key] = decision_emoji
        else:
            config.pop(emoji_key, None)
        config.pop(other_emoji_key, None)

        ping_role_ids: list[int] = []
        boss_key = int(config.get("active_boss_expires_at") or config.get("active_boss_message_id") or 0)
        if decision == "hit":
            fighter_ids = self.fighter_role_ids(guild_id)
            if fighter_ids and int(config.get("fighter_roles_pinged_boss_key") or 0) != boss_key:
                ping_role_ids = fighter_ids

        await self.persist_config()
        if ping_role_ids and await self.send_fighter_ping_message(guild_id, ping_role_ids):
            config["fighter_roles_pinged_boss_key"] = boss_key
            config["fighter_role_pinged_boss_key"] = boss_key
            await self.persist_config()
        if self.boss_sticky_enabled(config):
            await self.upsert_boss_decision_message(guild_id, force_repost=True)
            sticky_note = ""
        else:
            sticky_note = " Sticky is currently off for this server."
        label = "HIT" if decision == "hit" else "SKIP"
        return f"✅ Boss decision set to **{label}**.{sticky_note}"

    @staticmethod
    def boss_sticky_enabled(config: dict[str, Any]) -> bool:
        return not bool(config.get("decision_sticky_disabled"))

    def boss_decision_default_content(self, config: dict[str, Any]) -> str:
        decision = str(config.get("boss_decision") or "pending")
        custom_text = str(config.get("sticky_custom_text") or "").strip()
        if custom_text:
            return custom_text
        if decision == "hit":
            emoji = str(config.get("boss_hit_emoji") or "").strip()
            return f"# HIT {emoji}".rstrip()
        if decision == "skip":
            emoji = str(config.get("boss_skip_emoji") or "").strip()
            return f"# SKIP {emoji}".rstrip()
        return "# Boss decision needed"

    def boss_sticky_mirror_content(self, guild_id: int, channel_id: int) -> str | None:
        """Return the current sticky text when it should follow an off-channel boss card."""
        config = self.cooldown_config.get(str(guild_id), {})
        configured_channel_id = int(config.get("channel_id") or 0)
        if (
            not configured_channel_id
            or configured_channel_id == int(channel_id)
            or not self.boss_sticky_enabled(config)
            or not int(config.get("decision_message_id") or 0)
            or str(config.get("last_result") or "active") != "active"
        ):
            return None
        if not (
            str(config.get("boss_decision") or "") in {"hit", "skip", "custom"}
            or str(config.get("sticky_custom_text") or "").strip()
        ):
            return None
        return self.boss_decision_default_content(config)

    async def send_fighter_ping_message(
        self,
        guild_id: int,
        role_ids: list[int],
    ) -> bool:
        """Send a real, persistent fighter-role alert separate from the sticky."""
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            return False
        mentions = self.role_mentions(role_ids)
        if not mentions:
            return False
        try:
            await channel.send(
                f"{mentions}\nThe guild boss was marked **HIT**. Fighters can start attacking.",
                allowed_mentions=discord.AllowedMentions(
                    roles=True,
                    users=False,
                    everyone=False,
                ),
            )
            return True
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send fighter-role alert for guild %s: %s", guild_id, exc)
            return False

    async def upsert_boss_decision_message(
        self,
        guild_id: int,
        *,
        force_repost: bool = False,
    ) -> None:
        config = self.cooldown_config.setdefault(str(guild_id), {})
        if locked(config) or not self.boss_sticky_enabled(config):
            return
        if not (
            str(config.get("boss_decision") or "") in {"hit", "skip", "custom"}
            or str(config.get("sticky_custom_text") or "").strip()
        ):
            return
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            return

        content = self.boss_decision_default_content(config)
        allowed_mentions = discord.AllowedMentions.none()

        message_id = int(config.get("decision_message_id") or 0)
        if force_repost and message_id:
            try:
                await channel.get_partial_message(message_id).delete()
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                pass
            config.pop("decision_message_id", None)
            message_id = 0

        try:
            if message_id:
                message = await channel.fetch_message(message_id)
                await message.edit(content=content, embed=None, view=None, allowed_mentions=allowed_mentions)
                return
        except discord.NotFound:
            config.pop("decision_message_id", None)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not edit boss decision sticky for guild %s: %s", guild_id, exc)
            return

        try:
            message = await channel.send(
                content=content,
                allowed_mentions=allowed_mentions,
            )
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send boss decision sticky for guild %s: %s", guild_id, exc)
            return
        config["decision_message_id"] = message.id
        await self.persist_config()

    async def clear_boss_decision_message(self, guild_id: int, *, preserve_disabled: bool = False) -> None:
        config = self.cooldown_config.setdefault(str(guild_id), {})
        message_id = int(config.get("decision_message_id") or 0)
        channel = await self.get_configured_channel(guild_id)
        if channel is not None and message_id:
            try:
                await channel.get_partial_message(message_id).delete()
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                pass
        changed = False
        keys = (
            "decision_message_id",
            "boss_decision",
            "boss_decision_by",
            "boss_decision_at",
            "sticky_custom_text",
            "fighter_role_pinged_boss_key",
            "fighter_roles_pinged_boss_key",
            "boss_hit_emoji",
            "boss_skip_emoji",
        )
        for key in keys:
            if key in config:
                config.pop(key, None)
                changed = True
        if changed:
            await self.persist_config()

    def should_refresh_boss_sticky_on_message(self, message: discord.Message) -> bool:
        if message.guild is None:
            return False
        config = self.cooldown_config.get(str(message.guild.id), {})
        if locked(config) or not self.boss_sticky_enabled(config):
            return False
        if int(config.get("channel_id") or 0) != message.channel.id:
            return False
        sticky_id = int(config.get("decision_message_id") or 0)
        if not sticky_id or sticky_id == message.id:
            return False
        return bool(
            str(config.get("boss_decision") or "") in {"hit", "skip", "custom"}
            or str(config.get("sticky_custom_text") or "").strip()
        )

    def queue_boss_sticky_refresh(self, guild_id: int) -> None:
        existing = self.boss_sticky_refresh_tasks.get(guild_id)
        if existing and not existing.done():
            return
        self.boss_sticky_refresh_tasks[guild_id] = asyncio.create_task(
            self.refresh_boss_sticky_after_chat(guild_id)
        )

    async def refresh_boss_sticky_after_chat(self, guild_id: int) -> None:
        try:
            await asyncio.sleep(0.75)
            await self.upsert_boss_decision_message(guild_id, force_repost=True)
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("Could not refresh boss decision sticky for guild %s", guild_id)
        finally:
            current = self.boss_sticky_refresh_tasks.get(guild_id)
            if current is asyncio.current_task():
                self.boss_sticky_refresh_tasks.pop(guild_id, None)

    def cog_unload(self) -> None:
        for task in getattr(self, "_recovery_tasks", ()):
            task.cancel()
        if getattr(self, "_lock_task", None):
            self._lock_task.cancel()
        for task in self.cooldown_tasks.values():
            task.cancel()
        self.cooldown_tasks.clear()
        for task in self.guild_boss_watch_tasks.values():
            task.cancel()
        self.guild_boss_watch_tasks.clear()
        for task in self.boss_sticky_refresh_tasks.values():
            task.cancel()
        self.boss_sticky_refresh_tasks.clear()
        self.boss_hp_refresh_locks.clear()
        self.battle_log_hp_cache.clear()
        if self.boss_report_task:
            self.boss_report_task.cancel()
            self.boss_report_task = None
        if self.boss_hp_reconcile_task:
            self.boss_hp_reconcile_task.cancel()
            self.boss_hp_reconcile_task = None
        if self.http_session and not self.http_session.closed:
            asyncio.create_task(self.http_session.close())

    # ── Cooldown channel setup + status check ─────────────────

    def build_setup_guide_embed(
        self,
        guild: discord.Guild,
        helper_prefix: str = HELPER_PREFIX_DEFAULT,
    ) -> discord.Embed:
        """Build the server-owner setup checklist and show known boss settings."""
        config = self.cooldown_config.get(str(guild.id), {})
        cooldown_channel_id = int(config.get("channel_id") or 0)
        report_channel_id = int(config.get("boss_report_channel_id") or 0)
        decision_roles = self.decision_role_ids(guild.id)
        fighter_roles = self.fighter_role_ids(guild.id)

        cooldown_status = (
            f"<#{cooldown_channel_id}>" if cooldown_channel_id else "**Not configured**"
        )
        report_status = (
            f"<#{report_channel_id}>" if report_channel_id else "**Not configured**"
        )
        decision_status = (
            self.role_mentions(decision_roles) if decision_roles else "**Manage Server only**"
        )
        fighter_status = (
            self.role_mentions(fighter_roles) if fighter_roles else "**No fighter role configured**"
        )
        boss_hit = helper_command(helper_prefix, "boss hit")
        boss_skip = helper_command(helper_prefix, "boss skip")
        team_short = helper_alias(helper_prefix, "ht")
        weapon_short = helper_alias(helper_prefix, "hw")
        dex_short = helper_alias(helper_prefix, "hwd")

        embed = discord.Embed(
            title="🛠️ OwO Boss Helper — Server Setup",
            description=(
                "Follow this checklist in order. Slash-command setup actions require "
                "**Manage Server**. Run `/channel-diagnostics` in any channel where "
                "the helper cannot read or respond."
            ),
            color=0x5865F2,
        )
        embed.add_field(
            name="1️⃣ Boss alerts and daily reports",
            value=(
                f"Boss alert channel: {cooldown_status}\n"
                f"Daily report channel: {report_status}\n\n"
                "• `/boss-cooldown-channel` — new boss, defeat, escape, and cooldown alerts.\n"
                "• `/boss-report-channel` — daily HIT/SKIP totals at Pacific midnight; "
                "leave the channel empty to disable reports.\n"
                f"• `{helper_command(helper_prefix, 'boss report')}` — repost the latest "
                "completed daily report in the current channel.\n"
                f"• `{helper_command(helper_prefix, 'top')}` or `/boss-leaderboard` — browse boss rankings."
            ),
            inline=False,
        )
        embed.add_field(
            name="2️⃣ Decision and fighter roles",
            value=(
                f"Decision controls: {decision_status}\n"
                f"Fighter HIT alert: {fighter_status}\n\n"
                f"• `/boss-decision-role` — roles allowed to use `{boss_hit}`, "
                f"`{boss_skip}`, and sticky controls. Decision roles are not pinged.\n"
                f"• Admins or decision roles: `{helper_command(helper_prefix, 'boss lock')}` / "
                f"`{helper_command(helper_prefix, 'boss unlock')}` after an active status. Blueprint optional. "
                "Grant View Channel, Read Message History, Send Messages and Manage Messages; Manage Server for AutoMod.\n"
                "• `/boss-fighter-role` — optional persistent role ping after **HIT**. "
                "Make each fighter role mentionable, or grant the bot **Mention "
                "@everyone, @here, and All Roles** in the boss-alert channel."
            ),
            inline=False,
        )
        embed.add_field(
            name="3️⃣ Boss-ticket board",
            value=(
                "• `/boss-ticket-channel` — choose the persistent ticket-board text channel or thread.\n"
                "• `/boss-ticket-manage` — remove/block tracked users and manage the "
                "optional nickname-marker feature.\n"
                "• `/boss-ticket-nickname` — personal nickname-marker control."
            ),
            inline=False,
        )
        embed.add_field(
            name="4️⃣ Server OwO prefix",
            value=(
                "The default short prefix is `w`. If this server uses another prefix, "
                f"run `{team_short} prefix o`, `{team_short} prefix g`, or "
                f"`{helper_command(helper_prefix, 'team prefix <prefix>')}`. "
                f"Run `{team_short} prefix` to show the current value."
            ),
            inline=False,
        )
        embed.add_field(
            name="5️⃣ Member guides",
            value=(
                f"• `{helper_command(helper_prefix, 'help')}` — current command overview.\n"
                f"• `{team_short} help` — saved teams, Smart replace, and Exact reset.\n"
                f"• `{weapon_short}` / `{helper_command(helper_prefix, 'weapons')}` "
                "— Neon weapon scanning setup.\n"
                f"• `{dex_short}` — preview the dex queue and open guided commands."
            ),
            inline=False,
        )
        embed.add_field(
            name="Required access",
            value=(
                "**Discord permissions:** View Channels, Send Messages, Embed Links, "
                "Read Message History, and Add Reactions.\n"
                "**Privileged intent:** Message Content. Server Members and Presence "
                "are not requested or required."
            ),
            inline=False,
        )
        embed.set_footer(
            text=f"Setup guide: /setup-guide or {helper_command(helper_prefix, 'setup')}"
        )
        return embed

    @app_commands.command(
        name="setup-guide",
        description="Show the server-owner checklist for configuring OwO Boss Helper.",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def setup_guide(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "❌ This command only works inside a server.", ephemeral=True
            )
            return
        helper_prefix = await get_guild_helper_prefix(guild.id)
        await interaction.response.send_message(
            embed=self.build_setup_guide_embed(guild, helper_prefix),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def send_prefix_setup_guide(self, message: discord.Message) -> None:
        guild = message.guild
        if guild is None:
            return
        helper_prefix = await get_guild_helper_prefix(guild.id)
        await safe_reply(
            message,
            embed=self.build_setup_guide_embed(guild, helper_prefix),
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def handle_helper_prefix_message(
        self,
        message: discord.Message,
        argument: str,
    ) -> None:
        guild = message.guild
        if guild is None:
            return
        current = await get_guild_helper_prefix(guild.id)
        value = re.sub(r"\s+", "", argument or "").strip()
        if not value:
            await safe_reply(
                message,
                f"This server's OwO Boss Helper prefix is `{current}`. "
                f"Use `{helper_command(current, 'help')}` for the guide. "
                "A server manager can change it with `/helper-prefix`.",
                mention_author=False,
            )
            return
        if not isinstance(message.author, discord.Member) or not (
            message.author.guild_permissions.manage_guild
            or message.author.guild_permissions.administrator
        ):
            await safe_reply(
                message,
                "Only members with **Manage Server** can change the helper prefix.",
                mention_author=False,
            )
            return
        prefix = normalize_helper_prefix(value)
        if prefix is None:
            await safe_reply(
                message,
                f"Use a no-space prefix up to **{MAX_HELPER_PREFIX_LENGTH}** characters. "
                "Examples: `?`, `bh`, or `!`.",
                mention_author=False,
            )
            return
        saved = await set_guild_helper_prefix(guild.id, prefix, message.author.id)
        await safe_reply(
            message,
            f"✅ Helper prefix saved as `{saved}`. "
            f"The old `{current}` helper prefix is no longer active here. "
            f"Use `{helper_command(saved, 'help')}` for the guide.",
            mention_author=False,
        )

    @app_commands.command(
        name="helper-prefix",
        description="View or change this server's OwO Boss Helper command prefix.",
    )
    @app_commands.describe(
        prefix="New helper prefix. Leave empty to show the current prefix."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def helper_prefix_command(
        self,
        interaction: discord.Interaction,
        prefix: str | None = None,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works inside a server.", ephemeral=True
            )
            return
        current = await get_guild_helper_prefix(interaction.guild_id)
        if prefix is None or not prefix.strip():
            await interaction.response.send_message(
                f"This server's helper prefix is `{current}`. "
                f"Use `{helper_command(current, 'help')}` for the guide.",
                ephemeral=True,
            )
            return
        normalized = normalize_helper_prefix(prefix)
        if normalized is None:
            await interaction.response.send_message(
                f"Use a no-space prefix up to **{MAX_HELPER_PREFIX_LENGTH}** characters. "
                "Examples: `?`, `bh`, or `!`.",
                ephemeral=True,
            )
            return
        saved = await set_guild_helper_prefix(
            interaction.guild_id,
            normalized,
            interaction.user.id,
        )
        await interaction.response.send_message(
            f"✅ Helper prefix changed from `{current}` to `{saved}`. "
            f"Use `{helper_command(saved, 'help')}` now; the old helper prefix is disabled.",
            ephemeral=True,
        )

    @app_commands.command(
        name="boss-cooldown-channel",
        description="Choose where automatic guild-boss cooldown alerts are sent.",
    )
    @app_commands.describe(channel="The channel that should receive cooldown and ready alerts")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def boss_cooldown_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        if guild is None:
            await interaction.followup.send("❌ This command only works inside a server.", ephemeral=True)
            return

        bot_member = guild.me or guild.get_member(self.bot.user.id)
        if bot_member is None:
            await interaction.followup.send("❌ I could not check my channel permissions.", ephemeral=True)
            return

        permissions = channel.permissions_for(bot_member)
        missing: list[str] = []
        if not permissions.view_channel:
            missing.append("View Channel")
        if not permissions.send_messages:
            missing.append("Send Messages")
        if not permissions.embed_links:
            missing.append("Embed Links")

        if missing:
            await interaction.followup.send(
                "❌ I need these permissions in that channel: " + ", ".join(missing),
                ephemeral=True,
            )
            return

        guild_key = str(guild.id)
        config = self.cooldown_config.setdefault(guild_key, {})
        config["channel_id"] = channel.id
        config.setdefault("cooldown_end", 0)
        config.setdefault("last_result", "ready")
        # Remove the old persistent-message field from earlier versions.
        config.pop("message_id", None)
        await self.persist_config()

        logger.info(
            "Cooldown channel configured for guild %s: #%s (%s)",
            guild.id,
            channel.name,
            channel.id,
        )

        helper_prefix = await get_guild_helper_prefix(guild.id)
        await interaction.followup.send(
            f"✅ Automatic boss cooldown alerts will be sent in {channel.mention}. "
            f"Boss helpers can use `{helper_command(helper_prefix, 'boss hit')}`, "
            f"`{helper_command(helper_prefix, 'boss skip')}`, or "
            f"`{helper_command(helper_prefix, 'sticky')}` there.",
            ephemeral=True,
        )

    @app_commands.command(
        name="boss-report-channel",
        description="Choose where the daily guild-boss HIT/SKIP report is sent.",
    )
    @app_commands.describe(
        channel="Daily report channel. Leave empty to disable daily reports."
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def boss_report_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "❌ This command only works inside a server.", ephemeral=True
            )
            return

        config = self.cooldown_config.setdefault(str(guild.id), {})
        if channel is None:
            config.pop("boss_report_channel_id", None)
            await self.persist_config()
            await interaction.response.send_message(
                "✅ Daily guild-boss reports are now disabled. Current counters were preserved.",
                ephemeral=True,
            )
            return

        bot_member = guild.me or guild.get_member(self.bot.user.id)
        if bot_member is None:
            await interaction.response.send_message(
                "❌ I could not check my channel permissions.", ephemeral=True
            )
            return
        permissions = channel.permissions_for(bot_member)
        missing: list[str] = []
        if not permissions.view_channel:
            missing.append("View Channel")
        if not permissions.send_messages:
            missing.append("Send Messages")
        if not permissions.embed_links:
            missing.append("Embed Links")
        if missing:
            await interaction.response.send_message(
                "❌ I need these permissions in that channel: " + ", ".join(missing),
                ephemeral=True,
            )
            return

        self.ensure_boss_report_cycle(config)
        config["boss_report_channel_id"] = channel.id
        await self.persist_config()
        await interaction.response.send_message(
            f"✅ Daily guild-boss reports will be sent in {channel.mention} at the "
            "Pacific-midnight reset. Reports count confirmed defeats as HIT and "
            "confirmed escapes as SKIP.",
            ephemeral=True,
        )

    @app_commands.command(
        name="boss-cooldown",
        description="Check the current guild boss and cooldown status.",
    )
    @app_commands.guild_only()
    async def boss_cooldown(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "❌ This command only works inside a server.", ephemeral=True
            )
            return

        config = self.cooldown_config.get(str(guild.id), {})
        if not config.get("channel_id"):
            await interaction.response.send_message(
                "⚠️ No cooldown channel is configured yet. A server manager can use "
                "`/boss-cooldown-channel`.",
                ephemeral=True,
            )
            return

        # Refresh the tracked OwO message immediately so this command does not have
        # to wait for the next fallback watcher cycle after a defeat or escape.
        await self.refresh_tracked_guild_boss_status(guild.id)
        config = self.cooldown_config.get(str(guild.id), {})

        await interaction.response.send_message(
            embed=self.build_cooldown_embed(config),
            ephemeral=True,
        )

    async def send_prefix_cooldown_status(self, message: discord.Message) -> None:
        """Reply publicly to `H boss cd` / `H boss cooldown`."""
        guild = message.guild
        if guild is None:
            return

        config = self.cooldown_config.get(str(guild.id), {})
        if not config.get("channel_id"):
            await safe_reply(message,
                "⚠️ Boss tracking has not been configured in this server yet. "
                "A server manager can use `/boss-cooldown-channel`.",
                mention_author=False,
            )
            return

        await self.refresh_tracked_guild_boss_status(guild.id)
        config = self.cooldown_config.get(str(guild.id), {})
        await safe_reply(message,
            embed=self.build_cooldown_embed(config),
            mention_author=False,
        )
        logger.info(
            "Prefix cooldown status requested by %s in guild %s",
            message.author,
            guild.id,
        )

    def build_help_embed(
        self,
        helper_prefix: str,
        owo_prefix: str,
    ) -> discord.Embed:
        """Build a Discord-limit-safe, server-prefix-aware command guide."""
        help_command = helper_command(helper_prefix, "help")
        boss_cd = helper_command(helper_prefix, "boss cd")
        boss_report = helper_command(helper_prefix, "boss report")
        boss_notify = helper_command(helper_prefix, "boss notify")
        compact_boss_notify = f"{helper_prefix}boss notify"
        boss_tickets = helper_command(helper_prefix, "boss t")
        boss_list = helper_command(helper_prefix, "boss list")
        boss_lookup = f"{helper_alias(helper_prefix, 'hbt')} <name/mention/ID>"
        boss_settings = helper_alias(helper_prefix, "hbs")
        boss_nickname = helper_alias(helper_prefix, "hbn")
        team_short = helper_alias(helper_prefix, "ht")
        weapon_short = helper_alias(helper_prefix, "hw")
        dex_short = helper_alias(helper_prefix, "hwd")
        rng_short = helper_alias(helper_prefix, "hrng")
        grind_command = helper_command(helper_prefix, "grind")
        sticky_command = helper_command(helper_prefix, "sticky")
        sticky_clear = helper_command(helper_prefix, "sticky clear")
        guide_help = helper_command(helper_prefix, "guide help")
        xp_help = helper_alias(helper_prefix, "hxp")
        xp_reminders = helper_alias(helper_prefix, "hreminders")
        vote_short = helper_alias(helper_prefix, "hv")

        embed = discord.Embed(
            title="🐾 OwO Boss Helper",
            description=(
                f"This server's helper prefix is `{helper_prefix}`. "
                f"Use `{help_command}` anytime to reopen this guide."
            ),
            color=0x5865F2,
        )
        embed.add_field(
            name=f"{self.ui_emoji('boss_appeared', '⚔️')} Boss command generator",
            value=(
                f"Send `owo boss i` or `{owo_command(owo_prefix, 'boss i')}`, then open pages `1/3`, `2/3`, "
                "and `3/3`. Copy the Neon command with three current/max pairs after `-hp`. "
                f"Show a status first to use `{helper_command(helper_prefix, 'boss lock')}` or "
                f"`{helper_command(helper_prefix, 'boss unlock')}` (test servers; admin or decision role)."
            ),
            inline=False,
        )
        embed.add_field(
            name="⏱️ Guild-boss status",
            value=(
                f"Use `{boss_cd}`, `{helper_command(helper_prefix, 'boss cooldown')}`, "
                "or `/boss-cooldown`. Managers "
                "configure alerts with `/boss-cooldown-channel`, decision helpers with "
                "`/boss-decision-role`, fighter pings with `/boss-fighter-role`, and "
                "daily reset reports with `/boss-report-channel`. Repost the latest "
                f"completed report with `{boss_report}`.\n"
                f"Browse rankings with `{helper_command(helper_prefix, 'top')}` "
                f"(`{helper_command(helper_prefix, 'leaderboard')}`) or `/boss-leaderboard`."
            ),
            inline=False,
        )
        embed.add_field(
            name="📌 Boss sticky notes and bot emojis",
            value=(
                "Write familiar bot emoji names inside braces, for example "
                "`{sword} {crit} {taunt}`, then reply to that note with "
                f"`{sticky_command}` in the configured boss channel. Weapons, passives, "
                "effects, animals, ranks, and stats use the bot's existing portable "
                "application emojis—no new emoji is uploaded. Browse every available "
                f"name and alias with `/guide-emojis`. Remove the note with `{sticky_clear}`."
            ),
            inline=False,
        )
        embed.add_field(
            name="🔔 Personal boss notifications",
            value=(
                f"Open `{boss_notify}`, `{compact_boss_notify}`, or `/boss-notify` "
                "for the opt-in DM guide. "
                "Watch minimum `WS`, `WC`, `BWC`, or `XP`; any `X2` or one "
                "specific reward's x2; and boss defeat/escape. Rules can repeat "
                "or apply to the current/next boss only."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎟️ Boss tickets",
            value=(
                f"Update with `owo boss t` or `{owo_command(owo_prefix, 'boss t')}`. "
                f"View with `{boss_tickets}`, `{boss_list}`, "
                f"`{helper_alias(helper_prefix, 'hbl')}`, or `/boss-ticket-list`; "
                f"look up members with `{boss_lookup}`. Managers use `{boss_settings}` "
                "or `/boss-ticket-manage`. Members use the board's **My settings**, "
                f"`{boss_nickname}`, or `/boss-ticket-nickname`. Top 10 battle logs "
                "automatically update your existing ticket counts across servers; inactive entries expire after 48 hours. "
                "Managers place the persistent board in a text channel or thread with "
                "/boss-ticket-channel."
            ),
            inline=False,
        )
        embed.add_field(
            name="💾 Team templates",
            value=(
                f"Use `{team_short} C <name>` to import a replied OwO team or confirm "
                f"an empty team, `{team_short}` or `{team_short}<number>` to open, "
                f"`{team_short} U <slot/name>` to "
                f"update, `{team_short} D <slot/name>` to delete, and "
                f"`{team_short} help` for the full guide. A saved team's **Smart "
                "replace** button lets the member choose the active team, Team 1, or "
                "Team 2, confirms the exact OwO page, then shows only required animal "
                "or weapon changes."
            ),
            inline=False,
        )
        embed.add_field(
            name="🧠 Pet XP and Knowledge reminders",
            value=(
                f"Open `{xp_help}` or `{helper_alias(helper_prefix, 'hexp')}` for the short XP guide. "
                f"Use `{xp_reminders}` or `/xp-reminders` to save normal and Knowledge weapon presets "
                "and choose 10/50/100/500/1,000-win prompts. `/xp-calc` forecasts levels and switching benefits; "
                "the helper reaction under an OwO team page opens its team-aware XP tools. "
                "Use `/grinding-report` for private, opt-in daily XP and boss rewards."
            ),
            inline=False,
        )
        embed.add_field(
            name="📚 Team guides",
            value=(
                f"Browse with `{helper_command(helper_prefix, 'guide')}` or `/team-guide`; "
                f"search by name, alias, category, or author with "
                f"`{helper_command(helper_prefix, 'guide <query>')}`. "
                f"Open `{guide_help}`, `{helper_command(helper_prefix, 'help guide')}`, "
                "or `/team-guide-help` for the complete author tutorial, Markdown and "
                "emoji-variable examples, special-animal aliases, and saved drafts. "
                "Trusted experts use `/team-guide-create` and `/team-guide-edit`; "
                "only the bot owner grants access with `/guide-expert`."
            ),
            inline=False,
        )
        embed.add_field(
            name="🐾 Public animal Dex",
            value=(
                f"Search with `{helper_command(helper_prefix, 'animal dex <animal>')}` or "
                f"`{helper_alias(helper_prefix, 'had')} <animal>`, or `/animal-dex`. "
                "The helper silently learns public stats from official OwO Dex responses; "
                "ordinary OwO Dex commands never trigger a duplicate helper reply."
            ),
            inline=False,
        )
        embed.add_field(
            name="🧾 Neon weapon dex",
            value=(
                f"➡️ Start with `{weapon_short}` or "
                f"`{helper_command(helper_prefix, 'weapons')}` and open every Neon page. "
                f"Use `{dex_short}` or `{helper_command(helper_prefix, 'dex')}` for "
                "alternating `ww` / `wuse` prompts. Filters and target members work, "
                f"for example `{dex_short} @member dagger mtap 100`. Start the guided "
                "session for mobile-friendly one-command prompts; use "
                f"`{dex_short} skip` for missing weapons and "
                f"`{helper_command(helper_prefix, 'stop')}` to pause. "
                f"`{weapon_short} stats` shows queue totals."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎲 Random number",
            value=(
                f"Use `{rng_short} <maximum>` or `{rng_short} <minimum>, <maximum>`, "
                f"or `/rng`. Compact values work, for example `{rng_short} 1M` and "
                f"`{rng_short} 100K, 2.5M`; the result is posted as full digits."
            ),
            inline=False,
        )
        embed.add_field(
            name="🗳️ Optional Top.gg vote",
            value=(
                f"Open `{helper_command(helper_prefix, 'vote')}`, `{vote_short}`, or "
                "`/vote` for the vote link, your recorded vote count, and an optional "
                "one-time reminder when you can vote again. Voting does not unlock or "
                "limit any feature, and every reminder has a one-click opt-out."
            ),
            inline=False,
        )
        embed.add_field(
            name="📱 TapDeck Lite for Android",
            value=(
                f"Use `{grind_command}`, `{helper_command(helper_prefix, 'tapdeck')}`, "
                "or `/tapdeck` for the Google Play download, current features, and "
                "privacy details. OwO's staff team reviewed the "
                "demonstrated one-tap/one-command "
                "workflow and confirmed it was allowed under the rules at the time; "
                "members remain responsible for current rules."
            ),
            inline=False,
        )
        embed.add_field(
            name="🛠️ Server-owner setup",
            value=(
                f"Use `/setup-guide` for a private checklist, or "
                f"`{helper_command(helper_prefix, 'setup')}` "
                "to post it in the current channel or thread. It covers alert/report channels, ticket "
                "boards, decision roles, optional fighter pings, permissions, and the "
                "separate OwO and helper prefixes. Change the helper prefix safely with "
                "`/helper-prefix`."
            ),
            inline=False,
        )
        embed.add_field(
            name="ℹ️ Project",
            value=(
                f"Use `{helper_command(helper_prefix, 'about')}` or `/about` for project information. "
                "Server managers can run `/channel-diagnostics` inside a problem "
                "channel or thread."
            ),
            inline=False,
        )
        embed.set_footer(text=f"Use {help_command} anytime to show this command guide.")
        return embed

    async def send_prefix_help(self, message: discord.Message) -> None:
        """Reply to this server's helper-prefix help command."""
        if message.guild is None:
            return
        owo_prefix = await get_guild_owo_prefix(message.guild.id)
        helper_prefix = await get_guild_helper_prefix(message.guild.id)
        embed = self.build_help_embed(helper_prefix, owo_prefix)

        await safe_reply(message, embed=embed, mention_author=False)
        logger.info(
            "Prefix help requested by %s in guild %s",
            message.author,
            message.guild.id,
        )

    @boss_cooldown_channel.error
    async def boss_cooldown_channel_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        message = f"❌ Could not set the cooldown channel: {error}"
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    # ── Startup / restoration ──────────────────────────────────

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._restored:
            return
        self._restored = True
        await ensure_ui_emojis(self.bot)
        if self.http_session is None or self.http_session.closed:
            self.http_session = aiohttp.ClientSession()
        await self.restore_cooldowns()
        self.restore_guild_boss_watchers()
        for gid, config in list(self.cooldown_config.items()):
            if config.get("moderated_expiry") and config["moderated_expiry"] <= time.time():
                await self.expire_unresolved(int(gid), config["moderated_expiry"])
            elif locked(config) and moderation_enabled(int(gid)):
                key = config["boss_lock"]
                guild = self.bot.get_guild(int(gid))
                if guild:
                    self.queue_reconciliation(guild, config, key)
        self._lock_task = asyncio.create_task(self.maintain_locks())
        await self.rollover_all_boss_reports()
        self.boss_report_task = asyncio.create_task(self.boss_report_loop())
        self.boss_hp_reconcile_task = asyncio.create_task(
            self.boss_hp_reconcile_loop()
        )
        logger.info(
            "Restored cooldown state for %s configured guild(s)",
            len(self.cooldown_config),
        )

    async def restore_cooldowns(self) -> None:
        """Resume active timers and announce readiness once if one ended offline."""
        now = int(time.time())
        changed = False

        for guild_key, config in list(self.cooldown_config.items()):
            try:
                guild_id = int(guild_key)
                cooldown_end = int(config.get("cooldown_end") or 0)
            except (TypeError, ValueError):
                continue

            # Clean up and unpin the old persistent status message from earlier versions.
            legacy_message_id = int(config.get("message_id") or 0)
            if legacy_message_id:
                try:
                    await self.unpin_legacy_status_message(guild_id, legacy_message_id)
                except Exception as exc:
                    logger.warning("Could not unpin old status message: %s", exc)
            if "message_id" in config:
                config.pop("message_id", None)
                changed = True

            # Older builds incorrectly created a five-minute cooldown after an
            # escape. Migrate that state to immediately ready without sending a
            # delayed or misleading cooldown-complete alert.
            if str(config.get("last_result") or "") == "escaped" and cooldown_end > 0:
                config["cooldown_end"] = 0
                changed = True
                logger.info("Removed legacy escape cooldown for guild %s", guild_id)
            elif cooldown_end > now:
                self.schedule_ready_update(guild_id, cooldown_end)
            elif cooldown_end > 0:
                # The bot was offline when a defeat cooldown ended. Mark it ready
                # and send the missed ready alert once after reconnecting.
                config["cooldown_end"] = 0
                config["last_result"] = "ready"
                changed = True
                try:
                    await self.send_ready_message(guild_id)
                except Exception as exc:
                    logger.warning("Could not restore cooldown for guild %s: %s", guild_id, exc)

        if changed:
            await self.persist_config()

    @staticmethod
    def ensure_boss_report_cycle(
        config: dict[str, Any],
        cycle: str | None = None,
    ) -> bool:
        target_cycle = cycle or current_boss_report_cycle()
        if str(config.get("boss_report_cycle") or "") == target_cycle:
            return False
        config["boss_report_cycle"] = target_cycle
        config["boss_report_defeated"] = 0
        config["boss_report_escaped"] = 0
        return True

    async def get_boss_report_channel(
        self,
        guild_id: int,
    ) -> discord.TextChannel | None:
        config = self.cooldown_config.get(str(guild_id), {})
        channel_id = int(config.get("boss_report_channel_id") or 0)
        if not channel_id:
            return None
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def send_boss_daily_report(
        self,
        guild_id: int,
        cycle: str,
        defeated: int,
        escaped: int,
    ) -> bool:
        channel = await self.get_boss_report_channel(guild_id)
        if channel is None:
            return False
        embed = self.build_boss_daily_report_embed(cycle, defeated, escaped)
        await self.add_boss_report_standings(embed, guild_id, cycle)
        try:
            await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            return True
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning(
                "Could not send daily boss report for guild %s: %s",
                guild_id,
                exc,
            )
            return False

    @staticmethod
    def build_boss_daily_report_embed(
        cycle: str,
        defeated: int,
        escaped: int,
        *,
        title: str = "Daily Guild Boss Report",
    ) -> discord.Embed:
        start, end = boss_report_cycle_bounds(cycle)
        embed = discord.Embed(
            title=title,
            description=f"Reporting period: <t:{start}:F> to <t:{end}:F>",
            color=0x5865F2,
        )
        embed.add_field(
            name="Total bosses",
            value=str(defeated + escaped),
            inline=False,
        )
        embed.add_field(name="Defeated (HIT)", value=str(defeated), inline=True)
        embed.add_field(name="Escaped (SKIP)", value=str(escaped), inline=True)
        return embed

    def boss_win_standings(self, cycle: str) -> list[tuple[int, int, discord.Guild, int]]:
        rows = []
        for guild in getattr(self.bot, "guilds", ()):
            config = self.cooldown_config.get(str(guild.id), {})
            latest = self.latest_boss_report(config)
            if config.get("boss_report_cycle") == cycle:
                wins = int(config.get("boss_report_defeated") or 0)
            elif latest is not None and latest[0] == cycle:
                wins = latest[1]
            else:
                wins = int((config.get("boss_win_history") or {}).get(cycle) or 0)
            if wins > 0:
                rows.append((wins, guild, int(config.get("owo_lifetime_defeated") or 0)))
        rows.sort(key=lambda row: (-row[0], row[1].id))
        standings = []
        rank, prior = 0, None
        for position, (wins, guild, lifetime) in enumerate(rows, 1):
            if wins != prior:
                rank, prior = position, wins
            standings.append((rank, wins, guild, lifetime))
        return standings

    async def add_boss_report_standings(
        self, embed: discord.Embed, guild_id: int, cycle: str
    ) -> None:
        for rank, _, guild, _ in self.boss_win_standings(cycle):
            if guild.id == guild_id:
                embed.add_field(name="Global standing", value=f"🏆 **#{rank}** · See `/boss-leaderboard`", inline=False)
                break
        tracker = getattr(self.bot, "get_cog", lambda _: None)("TicketTracker")
        highest_hit = getattr(tracker, "highest_recorded_hit", None)
        if callable(highest_hit):
            highest = await highest_hit(cycle, guild_id)
            if highest:
                embed.add_field(name="Top hit of the day", value=highest, inline=False)

    async def build_boss_leaderboard(
        self, guild_id: int, board: str, today: bool, *, page: int = 0,
    ) -> tuple[discord.Embed, int, int]:
        cycle = current_boss_report_cycle()
        if not today:
            cycle = (date.fromisoformat(cycle) - timedelta(days=1)).isoformat()
        title = dict(BOSS_BOARD_OPTIONS)[board]
        if board == "daily" and not today:
            title = "Global · Bosses defeated yesterday"
        if board in {"server", "server_all"}:
            guild = self.bot.get_guild(guild_id)
            if guild is not None:
                label = "Top hitters" if board == "server" else "Best one-ticket hit per player"
                title = f"{boss_board_name(guild)} · {label}"
        embed = discord.Embed(title=title, color=0x5865F2)
        lines = []
        pages = 1
        if board == "daily":
            lines = [
                f"`{rank:>2}  {wins:>7,}` {boss_board_name(guild)}"
                for rank, wins, guild, _ in self.boss_win_standings(cycle)
            ]
        elif board == "lifetime":
            rows = sorted(
                ((int(self.cooldown_config.get(str(guild.id), {}).get("owo_lifetime_defeated") or 0), guild)
                 for guild in self.bot.guilds),
                key=lambda row: (-row[0], row[1].id),
            )
            lines = [
                f"`{rank:>2}  {total:>7,}` {boss_board_name(guild)}"
                for rank, (total, guild) in enumerate(rows, 1) if total > 0
            ]
        else:
            tracker = self.bot.get_cog("TicketTracker")
            if tracker is not None:
                lines, page, pages = await tracker.damage_leaderboard_page(
                    board, cycle, guild_id, page=page, limit=BOSS_BOARD_PAGE_SIZE,
                )
        if board in {"daily", "lifetime"}:
            pages = max(1, (len(lines) + BOSS_BOARD_PAGE_SIZE - 1) // BOSS_BOARD_PAGE_SIZE)
            page = max(0, min(page, pages - 1))
            start = page * BOSS_BOARD_PAGE_SIZE
            lines = lines[start:start + BOSS_BOARD_PAGE_SIZE]
        elif not lines:
            page = 0
        period = "All time" if board in {"lifetime", "hit_all", "server_all"} else f"{cycle} · Pacific"
        heading = {
            "server": f"`{'#':>3}` `{'Damage':>10}` `{'Tix':>3}` **Player**",
            "server_all": f"`{'#':>3}` `{'Damage':>10}` **Player · Log**",
            "hit_all": f"`{'#':>3}` `{'Damage':>10}` **Server · Player · Log**",
            "daily": "` #  Defeated`  **Server**",
            "lifetime": "` #  Defeated`  **Server**",
        }.get(board, f"`{'#':>3}` `{'Damage':>10}` **Server**")
        prefix = f"**{period}**\n\n"
        # Discord limits embed descriptions to 4096 characters. Preserve all
        # twenty rows and their first scroll; sacrifice only extra scrolls.
        description_size = len(prefix) + len(heading) + sum(len(line) + 1 for line in lines)
        if board == "server" and description_size > 4096:
            for keep in (2, 1):
                for i in range(len(lines) - 1, -1, -1):
                    scrolls = list(re.finditer(r" \[📜\]\(https://owobot\.com/battle-log\?uuid=[0-9a-f-]+\)", lines[i]))
                    if len(scrolls) > keep:
                        shortened = lines[i][:scrolls[keep].start()]
                        description_size -= len(lines[i]) - len(shortened)
                        lines[i] = shortened
                    if description_size <= 4096:
                        break
                if description_size <= 4096:
                    break
        embed.description = prefix + (heading + "\n" + "\n".join(lines) if lines else "No recorded results yet.")
        if board == "server":
            embed.add_field(
                name="Missing a hit?",
                value="Turn on **Guild Boss Result Notifications** in `owo settings`, "
                      "then open the boss result in `owomail` to record its logs.",
                inline=False,
            )
        return embed, page, pages

    @app_commands.command(name="boss-leaderboard", description="Browse guild-boss wins and damage rankings.")
    @app_commands.guild_only()
    async def boss_leaderboard(self, interaction: discord.Interaction, today: bool = True) -> None:
        await interaction.response.defer()
        view = BossLeaderboardView(self, interaction.guild_id, interaction.user.id, today)
        await interaction.followup.send(
            embed=await view.render(),
            view=view, allowed_mentions=discord.AllowedMentions.none(),
        )

    @staticmethod
    def latest_boss_report(config: dict[str, Any]) -> tuple[str, int, int] | None:
        report = config.get("boss_report_latest")
        if not isinstance(report, dict):
            return None
        cycle = str(report.get("cycle") or "")
        try:
            boss_report_cycle_bounds(cycle)
            defeated = max(0, int(report.get("defeated") or 0))
            escaped = max(0, int(report.get("escaped") or 0))
        except (TypeError, ValueError):
            return None
        return cycle, defeated, escaped

    async def send_latest_boss_report(self, message: discord.Message) -> None:
        guild = message.guild
        if guild is None:
            return
        await self.rollover_boss_report(guild.id)
        config = self.cooldown_config.get(str(guild.id), {})
        report = self.latest_boss_report(config)
        if report is None:
            await safe_reply(
                message,
                "No completed guild-boss report has been recorded for this server yet. "
                "The first one becomes available after the next Pacific-midnight reset.",
                mention_author=False,
            )
            return
        cycle, defeated, escaped = report
        embed = self.build_boss_daily_report_embed(cycle, defeated, escaped, title="Latest Guild Boss Report")
        await self.add_boss_report_standings(embed, guild.id, cycle)
        await safe_reply(
            message,
            embed=embed,
            mention_author=False,
        )

    @staticmethod
    def queue_pending_boss_report(
        config: dict[str, Any],
        cycle: str,
        defeated: int,
        escaped: int,
    ) -> None:
        raw_pending = config.get("boss_report_pending")
        pending = raw_pending if isinstance(raw_pending, list) else []
        if not any(
            isinstance(item, dict) and str(item.get("cycle") or "") == cycle
            for item in pending
        ):
            pending.append(
                {
                    "cycle": cycle,
                    "defeated": defeated,
                    "escaped": escaped,
                }
            )
        config["boss_report_pending"] = pending[-7:]

    async def retry_pending_boss_reports(
        self,
        guild_id: int,
        config: dict[str, Any],
    ) -> None:
        raw_pending = config.get("boss_report_pending")
        if not isinstance(raw_pending, list) or not raw_pending:
            return
        remaining: list[dict[str, Any]] = []
        for item in raw_pending:
            if not isinstance(item, dict):
                continue
            cycle = str(item.get("cycle") or "")
            try:
                defeated = int(item.get("defeated") or 0)
                escaped = int(item.get("escaped") or 0)
                boss_report_cycle_bounds(cycle)
            except (TypeError, ValueError):
                continue
            if not await self.send_boss_daily_report(
                guild_id,
                cycle,
                defeated,
                escaped,
            ):
                remaining.append(item)
        if remaining:
            config["boss_report_pending"] = remaining[-7:]
        else:
            config.pop("boss_report_pending", None)
        await self.persist_config()

    async def rollover_boss_report(
        self,
        guild_id: int,
        target_cycle: str | None = None,
    ) -> None:
        config = self.cooldown_config.setdefault(str(guild_id), {})
        target = target_cycle or current_boss_report_cycle()
        previous = str(config.get("boss_report_cycle") or "")
        if not previous:
            self.ensure_boss_report_cycle(config, target)
            await self.persist_config()
            return
        if previous == target:
            if config.get("boss_report_channel_id"):
                await self.retry_pending_boss_reports(guild_id, config)
            return

        defeated = int(config.get("boss_report_defeated") or 0)
        escaped = int(config.get("boss_report_escaped") or 0)
        config["boss_report_latest"] = {
            "cycle": previous,
            "defeated": defeated,
            "escaped": escaped,
        }
        history = config.setdefault("boss_win_history", {})
        if defeated:
            history[previous] = defeated
        for old_cycle in sorted(history)[:-14]:
            del history[old_cycle]
        # Advance before any Discord I/O: an arriving result must not be
        # overwritten when a concurrent report finishes sending.
        self.ensure_boss_report_cycle(config, target)
        if config.get("boss_report_channel_id"):
            await self.retry_pending_boss_reports(guild_id, config)
            sent = await self.send_boss_daily_report(
                guild_id,
                previous,
                defeated,
                escaped,
            )
            if not sent:
                self.queue_pending_boss_report(
                    config,
                    previous,
                    defeated,
                    escaped,
                )
        await self.persist_config()

    async def rollover_all_boss_reports(self) -> None:
        target = current_boss_report_cycle()
        for guild_key in list(self.cooldown_config):
            try:
                guild_id = int(guild_key)
            except (TypeError, ValueError):
                continue
            await self.rollover_boss_report(guild_id, target)

    async def boss_report_loop(self) -> None:
        try:
            while not self.bot.is_closed():
                reset_at = next_boss_report_reset_timestamp()
                await asyncio.sleep(max(1, reset_at - time.time() + 1))
                await self.rollover_all_boss_reports()
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("Daily boss report loop stopped unexpectedly")

    async def record_boss_report_outcome(self, guild_id: int, outcome: str, event_time: int) -> None:
        if outcome not in {"defeated", "escaped"}:
            return
        config = self.cooldown_config.setdefault(str(guild_id), {})
        cycle = current_boss_report_cycle(datetime.fromtimestamp(event_time, tz=PACIFIC))
        if config.get("boss_report_cycle") == cycle:
            # If the event just beat midnight, credit it before the report is sent.
            adjust_boss_report(config, cycle, outcome, 1)
            await self.rollover_boss_report(guild_id)
        else:
            await self.rollover_boss_report(guild_id)
            adjust_boss_report(config, cycle, outcome, 1)
        await self.persist_config()

    async def persist_config(self):
        # Coalesce callers until snapshot time. A later mutation must wait for
        # its own snapshot. Cancellation of a listener cannot cancel a write.
        async def write():
            async with self._write_lock:
                self._pending_write = None
                snapshot = deepcopy(self.cooldown_config)
                await asyncio.to_thread(save_cooldown_config, snapshot)

        if not hasattr(self, "_write_lock"):
            self._write_lock = asyncio.Lock()
        if not getattr(self, "_pending_write", None):
            self._pending_write = asyncio.create_task(write())
        await asyncio.shield(self._pending_write)

    async def detect_hp_from_raw(self, data: dict[str, Any]) -> tuple[tuple[str, int] | None, float]:
        started = time.perf_counter()
        if self.http_session is None or self.http_session.closed:
            self.http_session = aiohttp.ClientSession()
        for url in extract_media_urls(data)[:8]:
            try:
                hp, confidence = await asyncio.wait_for(
                    self.media.read(self.http_session, url, self.hp_templates, read_hp_pair), 12
                )
                if hp is not None:
                    logger.info("HP image detected (confidence %.2f) image_ms=%.1f",
                                confidence, 1000 * (time.perf_counter() - started))
                    return hp, confidence
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue
        return None, 0.0

    def has_recent_generated_boss_command(
        self,
        guild_id: int,
        *,
        now: int | None = None,
    ) -> bool:
        """Return whether a saved command can still belong to the current boss."""
        config = self.cooldown_config.get(str(guild_id), {})
        command = str(config.get("generated_boss_command") or "")
        try:
            created_at = int(config.get("generated_boss_created_at") or 0)
            bound_expiry = int(config.get("generated_boss_bound_expiry") or 0)
        except (TypeError, ValueError):
            return False
        if not command or " -hp " not in command or not created_at:
            return False
        age = int(now or time.time()) - created_at
        max_age = (
            BOSS_COMMAND_BOUND_MAX_AGE_SECONDS
            if bound_expiry
            else BOSS_COMMAND_UNBOUND_MAX_AGE_SECONDS
        )
        return -60 <= age <= max_age and (not bound_expiry or bound_expiry > (now or time.time()))

    def should_refresh_generated_boss_command(
        self,
        guild_id: int,
        message_id: int,
        data: dict[str, Any],
    ) -> bool:
        """Use cheap payload text unless this status message is already known."""
        if not self.has_recent_generated_boss_command(guild_id):
            return False
        config = self.cooldown_config.get(str(guild_id), {})
        replies = config.get("generated_boss_replies")
        if isinstance(replies, dict) and str(message_id) in replies:
            return True
        return is_guild_boss_status(data)

    def get_boss_hp_refresh_lock(self, guild_id: int) -> asyncio.Lock:
        return self.boss_hp_refresh_locks.setdefault(guild_id, asyncio.Lock())

    async def fetch_battle_log_hp(self, uuid: str) -> BattleLogHP | None:
        """Fetch and decode one immutable public OwO battle log."""
        now = time.monotonic()
        cached = self.battle_log_hp_cache.get(uuid)
        if cached:
            cached_at, result = cached
            ttl = (
                BATTLE_LOG_SUCCESS_CACHE_SECONDS
                if result is not None
                else BATTLE_LOG_FAILURE_CACHE_SECONDS
            )
            if now - cached_at <= ttl:
                return result

        if self.http_session is None or self.http_session.closed:
            self.http_session = aiohttp.ClientSession()

        result: BattleLogHP | None = None
        for template in BATTLE_LOG_API_URLS:
            url = template.format(uuid=uuid)
            try:
                async with self.http_session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=15),
                    headers={"User-Agent": "OwOBossHelper/0.14"},
                ) as response:
                    if response.status != 200:
                        continue
                    if (
                        response.content_length is not None
                        and response.content_length > BATTLE_LOG_MAX_RESPONSE_BYTES
                    ):
                        logger.warning("Rejected oversized battle log %s", uuid)
                        break
                    body = await read_bounded_http_body(
                        response,
                        BATTLE_LOG_MAX_RESPONSE_BYTES,
                    )
                payload = json.loads(body)
                result = await asyncio.to_thread(extract_battle_log_hp, payload, uuid)
                break
            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                json.JSONDecodeError,
                UnicodeDecodeError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                OverflowError,
                RecursionError,
            ) as exc:
                logger.debug("Could not read battle log %s from %s: %s", uuid, url, exc)

        self.battle_log_hp_cache[uuid] = (now, result)
        if len(self.battle_log_hp_cache) > 1_000:
            oldest = min(
                self.battle_log_hp_cache,
                key=lambda key: self.battle_log_hp_cache[key][0],
            )
            self.battle_log_hp_cache.pop(oldest, None)
        return result

    async def freshest_battle_log_hp(self, uuids: list[str]) -> BattleLogHP | None:
        """Fetch a bounded set and select by OwO's own battle timestamp."""
        semaphore = asyncio.Semaphore(4)

        async def fetch_one(uuid: str) -> BattleLogHP | None:
            async with semaphore:
                return await self.fetch_battle_log_hp(uuid)

        if len(uuids) > BATTLE_LOG_MAX_LINKS:
            half = BATTLE_LOG_MAX_LINKS // 2
            uuids = uuids[:half] + uuids[-half:]
        tasks = [asyncio.create_task(fetch_one(uuid)) for uuid in uuids]
        done, pending = await asyncio.wait(tasks, timeout=20)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        valid: list[BattleLogHP] = []
        for task in done:
            try:
                result = task.result()
            except Exception:
                continue
            if isinstance(result, BattleLogHP):
                valid.append(result)
        return max(valid, key=lambda result: result.timestamp_ms) if valid else None

    @staticmethod
    def battle_log_matches_boss_lifetime(
        result: BattleLogHP,
        expiry: int | None,
    ) -> bool:
        if not expiry:
            return True
        earliest = (int(expiry) - BOSS_COMMAND_BOUND_MAX_AGE_SECONDS) * 1_000
        latest = (int(expiry) + 60) * 1_000
        return earliest <= result.timestamp_ms <= latest

    async def upsert_generated_boss_reply(
        self,
        guild_id: int,
        channel_id: int,
        source_message_id: int,
        command: str,
    ) -> None:
        """Create one reply per OwO status card, editing it as fresher logs appear."""
        config = self.cooldown_config.setdefault(str(guild_id), {})
        if locked(config) or source_message_id in config.get("removed_cards", []):
            return
        raw_replies = config.get("generated_boss_replies")
        replies = dict(raw_replies) if isinstance(raw_replies, dict) else {}
        key = str(source_message_id)
        entry = replies.get(key)
        entry = entry if isinstance(entry, dict) else {}
        content = format_blueprint(command, config.get("generated_boss_max_hp"), config.get("generated_boss_unknown"))
        same_command = entry.get("content") == content
        reply_id = int(entry.get("reply_id") or 0)
        if same_command and reply_id and bool(entry.get("sticky_mirror_checked")):
            return

        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return
        get_partial_message = getattr(channel, "get_partial_message", None)
        if not callable(get_partial_message):
            return

        if reply_id and not same_command:
            try:
                await get_partial_message(reply_id).edit(content=content)
            except discord.NotFound:
                reply_id = 0
            except (discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Could not update exact boss HP reply %s: %s", reply_id, exc)
                return

        if not reply_id:
            try:
                sent = await channel.send(
                    content,
                    reference=get_partial_message(source_message_id),
                    mention_author=False,
                )
                reply_id = sent.id
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logger.warning(
                    "Could not post exact boss HP below status %s: %s",
                    source_message_id,
                    exc,
                )
                return

        # The configured alert channel keeps its normal persistent sticky. For a
        # boss card checked elsewhere, place one independent copy immediately
        # after the generated command so members also see HIT/SKIP/custom advice.
        # Record the attempt per OwO card so later battle-log edits never spam it.
        if not bool(entry.get("sticky_mirror_checked")):
            entry["sticky_mirror_checked"] = True
            sticky_content = self.boss_sticky_mirror_content(guild_id, channel_id)
            if sticky_content:
                try:
                    sticky_message = await channel.send(
                        sticky_content,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    entry["sticky_mirror_id"] = sticky_message.id
                    entry["sticky_mirror_content"] = sticky_content
                except (discord.Forbidden, discord.HTTPException) as exc:
                    logger.warning(
                        "Could not mirror boss sticky below status %s: %s",
                        source_message_id,
                        exc,
                    )

        replies[key] = {
            **entry,
            "reply_id": reply_id,
            "content": content,
            "command": command,
            "updated_at": int(time.time()),
        }
        if len(replies) > 50:
            replies = dict(
                sorted(
                    replies.items(),
                    key=lambda item: int((item[1] or {}).get("updated_at") or 0),
                )[-50:]
            )
        config["generated_boss_replies"] = replies
        await self.persist_config()

    async def refresh_generated_boss_command_from_logs(
        self,
        guild_id: int,
        channel_id: int,
        source_message_id: int,
        data: dict[str, Any],
    ) -> None:
        """Repost the saved command and upgrade its HP from the freshest public log."""
        async with self.get_boss_hp_refresh_lock(guild_id):
            if not self.has_recent_generated_boss_command(guild_id):
                return
            if not is_explicit_active_boss_status(data):
                return

            config = self.cooldown_config.setdefault(str(guild_id), {})
            command = str(config.get("generated_boss_command") or "")
            expiry = extract_future_boss_expiry(data)
            bound_expiry = int(config.get("generated_boss_bound_expiry") or 0)
            if not bound_expiry and expiry and (config.get("generated_boss_max_hp") or "/" in command):
                # A new status alone cannot establish which unbound inventory provided these maxima.
                return
            if bound_expiry and expiry and bound_expiry != expiry:
                logger.info(
                    "Ignored boss HP card %s in guild %s: expiry %s does not match %s",
                    source_message_id,
                    guild_id,
                    expiry,
                    bound_expiry,
                )
                return

            changed = False
            latest_status_message_id = max(
                int(config.get("generated_boss_latest_status_message_id") or 0),
                int(config.get("active_boss_message_id") or 0),
            )
            if latest_status_message_id and source_message_id < latest_status_message_id:
                # Preserve replies under older cards, but never rewrite one after a
                # newer active OwO status has become authoritative.
                return
            if (
                source_message_id
                != int(config.get("generated_boss_latest_status_message_id") or 0)
                or channel_id
                != int(config.get("generated_boss_latest_status_channel_id") or 0)
            ):
                config["generated_boss_latest_status_message_id"] = source_message_id
                config["generated_boss_latest_status_channel_id"] = channel_id
                changed = True
            if not bound_expiry and expiry:
                if int(config.get("last_outcome_event_time") or 0) >= int(config.get("generated_boss_created_at") or 0):
                    return
                config["generated_boss_bound_expiry"] = expiry
                bound_expiry = expiry
                changed = True

            if changed:
                await self.persist_config()
            # Put the currently best command under the status card immediately.
            # A public log fetch may then upgrade this same reply in place.
            await self.upsert_generated_boss_reply(
                guild_id,
                channel_id,
                source_message_id,
                command,
            )
            changed = False

            # Components V2 stores link destinations in nested `url` values. They
            # are not part of the rendered label text, so inspect the full payload.
            uuids = extract_battle_log_uuids_from_payload(data)
            freshest = await self.freshest_battle_log_hp(uuids) if uuids else None
            previous_timestamp = int(config.get("generated_boss_log_date_ms") or 0)
            if (
                freshest is not None
                and freshest.timestamp_ms > previous_timestamp
                and freshest.timestamp_ms >= config.get("generated_boss_capture_ms", 0)
                and config.get("generated_boss_bound_expiry") == expiry
                and config.get("generated_boss_command") == command
                and (not config.get("active_boss_expires_at") or config["active_boss_expires_at"] == expiry)
                and not any(m and h > m for h, m in zip(freshest.final_hp, config.get("generated_boss_max_hp") or []))
                and self.battle_log_matches_boss_lifetime(freshest, expiry or bound_expiry)
            ):
                try:
                    _, limits = command_hp(command, config.get("generated_boss_max_hp"))
                    if any(a and b and a != b for a, b in zip(limits, freshest.max_hp)):
                        return
                    limits = [a or b for a, b in zip(limits, freshest.max_hp)]
                    # An old placeholder must not invalidate a newly verified lower maximum.
                    command = replace_command_hp(command, freshest.final_hp)
                    command = replace_command_hp(command, freshest.final_hp, limits)
                except (TypeError, ValueError):
                    return
                config["generated_boss_max_hp"] = limits
                config["generated_boss_command"] = command
                config["generated_boss_hp"] = list(freshest.final_hp)
                config["generated_boss_unknown"] = []
                config["generated_boss_log_uuid"] = freshest.uuid
                config["generated_boss_log_date_ms"] = freshest.timestamp_ms
                changed = True
                logger.info(
                    "Exact boss HP from log %s in guild %s: %s",
                    freshest.uuid,
                    guild_id,
                    ",".join(map(str, freshest.final_hp)),
                )

            if changed:
                await self.persist_config()
                if locked(config):
                    await self.refresh_lock_sticky(guild_id, config)
                    return
                await self.upsert_generated_boss_reply(
                    guild_id,
                    channel_id,
                    source_message_id,
                    command,
                )

    async def reconcile_generated_boss_commands_once(self) -> None:
        """Refresh the newest active boss card when a gateway edit was missed."""
        for guild_key, raw_config in list(self.cooldown_config.items()):
            try:
                guild_id = int(guild_key)
            except (TypeError, ValueError):
                continue
            if not self.has_recent_generated_boss_command(guild_id):
                continue
            watcher = getattr(self, "guild_boss_watch_tasks", {}).get(guild_id)
            if watcher and not watcher.done() and raw_config.get("active_boss_message_id") == raw_config.get("generated_boss_latest_status_message_id"):
                continue
            config = raw_config if isinstance(raw_config, dict) else {}
            candidates = [
                (
                    int(config.get("generated_boss_latest_status_message_id") or 0),
                    int(config.get("generated_boss_latest_status_channel_id") or 0),
                ),
                (
                    int(config.get("active_boss_message_id") or 0),
                    int(config.get("active_boss_channel_id") or 0),
                ),
            ]
            message_id, channel_id = max(candidates, key=lambda item: item[0])
            if not message_id or not channel_id or message_id in config.get("removed_cards", []):
                continue
            data = await self.fetch_guild_boss_message(
                guild_id,
                channel_id,
                message_id,
            )
            if not data:
                continue
            author_id = int((data.get("author") or {}).get("id", 0) or 0)
            if author_id != OWO_BOT_ID or not is_explicit_active_boss_status(data):
                continue
            await self.refresh_generated_boss_command_from_logs(
                guild_id,
                channel_id,
                message_id,
                data,
            )

    async def boss_hp_reconcile_loop(self) -> None:
        """Poll active generated commands every five minutes as an edit fallback.

        Gateway message edits remain the immediate path. The slower poll exists
        only to recover a missed event and avoids competing with normal Discord
        traffic across every configured guild.
        """
        while True:
            try:
                await self.reconcile_generated_boss_commands_once()
                await asyncio.sleep(BOSS_HP_RECONCILE_SECONDS)
            except asyncio.CancelledError:
                return
            except Exception:
                logger.exception("Could not reconcile generated boss HP commands")
                await asyncio.sleep(BOSS_HP_RECONCILE_SECONDS)

    def is_spawn_window_open(self, guild_id: int) -> bool:
        """True only when the guild can legitimately receive a new boss."""
        if not self.is_boss_tracking_enabled(guild_id):
            return False
        config = self.cooldown_config.get(str(guild_id), {})
        if config.get("active_boss_message_id"):
            return False
        return int(config.get("cooldown_end") or 0) <= int(time.time())

    def should_inspect_guild_boss_gateway(self, guild_id: int) -> bool:
        """Inspect gateway payloads only while active or able to spawn.

        During a defeat cooldown no boss can appear, so unrelated OwO traffic is
        ignored completely. While a boss is active, gateway payloads are still
        inspected cheaply so a newer status card can replace the tracked one.
        """
        if not self.is_boss_tracking_enabled(guild_id):
            return False
        config = self.cooldown_config.get(str(guild_id), {})
        if config.get("active_boss_message_id"):
            return True
        return self.is_spawn_window_open(guild_id)

    def is_tracked_boss_message(
        self, guild_id: int, channel_id: int, message_id: int
    ) -> bool:
        config = self.cooldown_config.get(str(guild_id), {})
        return (
            int(config.get("active_boss_channel_id") or 0) == channel_id
            and int(config.get("active_boss_message_id") or 0) == message_id
        )

    def is_known_active_boss_message(self, guild_id: int, message_id: int) -> bool:
        """Return whether this message was an official active card for this boss."""
        config = self.cooldown_config.get(str(guild_id), {})
        return int(message_id or 0) in active_boss_message_ids(config)

    def get_guild_boss_fetch_lock(self, guild_id: int) -> asyncio.Lock:
        locks = getattr(self, "guild_boss_fetch_locks", None)
        if locks is None:
            locks = {}
            self.guild_boss_fetch_locks = locks
        return locks.setdefault(guild_id, asyncio.Lock())

    def remember_guild_boss_message(
        self,
        channel_id: int,
        message_id: int,
        data: dict[str, Any] | None,
        *,
        edit_version: str = "",
    ) -> None:
        """Keep one very short-lived raw payload to collapse Discord edit bursts."""
        cache = getattr(self, "guild_boss_message_cache", None)
        if cache is None:
            cache = {}
            self.guild_boss_message_cache = cache
        if not edit_version and isinstance(data, dict):
            edit_version = str(data.get("edited_timestamp") or "")
        cache[(channel_id, message_id)] = (
            time.monotonic(),
            edit_version,
            data,
        )
        overflow = len(cache) - BOSS_MESSAGE_FETCH_CACHE_LIMIT
        if overflow > 0:
            oldest = sorted(cache, key=lambda key: cache[key][0])[:overflow]
            for key in oldest:
                cache.pop(key, None)

    async def fetch_guild_boss_message(
        self,
        guild_id: int,
        channel_id: int,
        message_id: int,
        *,
        max_age: float = BOSS_MESSAGE_FETCH_CACHE_SECONDS,
        edit_version: str = "",
    ) -> dict[str, Any] | None:
        """Coalesce concurrent and bursty GETs for the same OwO boss card."""
        cache = getattr(self, "guild_boss_message_cache", None)
        if cache is None:
            cache = {}
            self.guild_boss_message_cache = cache
        key = (channel_id, message_id)

        def recent() -> tuple[bool, dict[str, Any] | None]:
            cached = cache.get(key)
            if cached is None:
                return False, None
            cached_at, cached_version, data = cached
            version_matches = not edit_version or cached_version == edit_version
            return (
                version_matches and time.monotonic() - cached_at <= max_age,
                data,
            )

        fresh, data = recent()
        if fresh:
            return data
        async with self.get_guild_boss_fetch_lock(guild_id):
            # Another raw edit, watcher, or reconciliation pass may have populated
            # the cache while this coroutine waited for the per-guild lock.
            fresh, data = recent()
            if fresh:
                return data
            data = await fetch_raw_message(self.bot, channel_id, message_id)
            self.remember_guild_boss_message(
                channel_id,
                message_id,
                data,
                edit_version=edit_version,
            )
            return data

    def get_guild_boss_outcome_lock(self, guild_id: int) -> asyncio.Lock:
        """Serialize defeat/escape handling so one boss emits one alert."""
        return self.guild_boss_outcome_locks.setdefault(guild_id, asyncio.Lock())

    def clear_active_boss_tracking(self, guild_id: int, reason: str) -> None:
        """Clear stale active-message fields without changing the known outcome."""
        config = self.cooldown_config.setdefault(str(guild_id), {})
        changed = False
        for key in (
            "active_boss_channel_id",
            "active_boss_message_id",
            "active_boss_message_ids",
            "active_boss_first_seen_at",
            "active_boss_expires_at",
            "active_boss_unverified",
        ):
            if key in config:
                config.pop(key, None)
                changed = True
        watcher = self.guild_boss_watch_tasks.get(guild_id)
        if watcher and watcher is not asyncio.current_task():
            watcher.cancel()
        if changed:
            logger.info("Cleared guild %s stale active boss state: %s", guild_id, reason)

    async def refresh_tracked_guild_boss_status(self, guild_id: int) -> None:
        """Reconcile the tracked boss before displaying a manual status check."""
        config = self.cooldown_config.get(str(guild_id), {})
        channel_id = int(config.get("active_boss_channel_id") or 0)
        message_id = int(config.get("active_boss_message_id") or 0)
        if not channel_id or not message_id or message_id in config.get("removed_cards", []):
            return

        now = int(time.time())
        expiry = int(config.get("active_boss_expires_at") or 0)
        last_boss_key = int(config.get("last_boss_key") or 0)
        last_result = str(config.get("last_result") or "")

        # A late copy of the completed boss card must never reactivate the boss.
        if (
            expiry
            and expiry == last_boss_key
            and last_result in {"defeated", "escaped", "ready"}
        ):
            self.clear_active_boss_tracking(
                guild_id,
                f"completed boss {expiry} was still marked active",
            )
            await self.persist_config()
            return

        # The watcher, H command, slash command, and edit bursts can overlap. The
        # short cache and per-guild lock collapse duplicate GETs safely.
        data = await self.fetch_guild_boss_message(
            guild_id,
            channel_id,
            message_id,
        )

        if not data:
            if expiry and expiry <= now:
                await self.finish_boss_escape(
                    guild_id,
                    message_id,
                    expiry,
                    boss_key=expiry,
                )
                return
            config = self.cooldown_config.setdefault(str(guild_id), {})
            if message_id in config.get("removed_cards", []) or int(config.get("active_boss_message_id") or 0) != message_id:
                return
            if not config.get("active_boss_unverified"):
                config["active_boss_unverified"] = True
                await self.persist_config()
            return

        if int((data.get("author") or {}).get("id", 0)) != OWO_BOT_ID:
            config = self.cooldown_config.setdefault(str(guild_id), {})
            config["active_boss_unverified"] = True
            await self.persist_config()
            return

        await self.track_latest_guild_boss_message(
            guild_id,
            channel_id,
            message_id,
            data,
        )

        config = self.cooldown_config.get(str(guild_id), {})
        expiry = int(config.get("active_boss_expires_at") or 0)
        if expiry and expiry <= int(time.time()) and config.get("active_boss_message_id"):
            await self.finish_boss_escape(
                guild_id,
                message_id,
                expiry,
                boss_key=expiry,
            )

    async def capture_inventory(self, guild_id, mid, data, session, title, description, page):
        cid = session.channel_id
        if page not in (1, 2, 3) or active_sessions.get(cid) is not session:
            return
        if session.owo_message_id not in (None, mid) or mid <= session.trigger_id:
            return
        session.owo_message_id = mid
        version = data.get("edited_timestamp") or data.get("timestamp")
        stamp = datetime.fromisoformat(version.replace("Z", "+00:00")).timestamp() if version else time.time()
        version_ms = int(stamp * 1000)
        if version_ms < session.page_versions.get(page, 0):
            return
        session.page_versions[page] = version_ms
        try:
            async with asyncio.timeout(18):
                async with self._guild_media[guild_id % len(self._guild_media)]:
                    hp, confidence = await self.detect_hp_from_raw(data)
                    if not hp or confidence < 0.65:
                        # One bounded retry for transient errors. Never import an edited different page.
                        retry = await self.fetch_guild_boss_message(guild_id, cid, mid)
                        if (retry and str((retry.get("author") or {}).get("id")) == str(OWO_BOT_ID)
                                and extract_boss_page_number(retry) == page and extract_boss_from_raw(retry)[0] == title
                                and (retry.get("edited_timestamp") or retry.get("timestamp")) == version):
                            hp, confidence = await self.detect_hp_from_raw(retry)
        except asyncio.TimeoutError:
            hp, confidence = None, 0.0
        if active_sessions.get(cid) is session:
            await process_boss_page(self, cid, mid, title, description, page, hp, confidence, version_ms)

    async def observe_display(self, guild_id, cid, mid, data, session=None):
        """Inventory pages are not fightable displays, even during a lock."""
        config = self.cooldown_config.get(str(guild_id), {})
        key = status_key(data)
        if key:
            if not self.is_boss_tracking_enabled(guild_id):
                # Servers without alerts can still opt into moderation. Do not
                # start notifications or report jobs merely to index a card.
                if mid < int(config.get("active_boss_message_id") or 0) or key < active_key(config):
                    return False
                if key == config.get("last_boss_key"):
                    return False
                config = self.cooldown_config.setdefault(str(guild_id), {})
                prior_notices = {}
                if key != active_key(config):
                    prior_notices = config.get("lock_notices", {})
                    new_occurrence(config)
                    config["active_boss_first_seen_at"] = int(time.time())
                config.update(active_boss_message_id=mid, active_boss_channel_id=cid,
                              active_boss_expires_at=key, last_result="active")
                config.pop("active_boss_unverified", None)
                if prior_notices:
                    await self.retire_notices(guild_id, prior_notices)
            kind = "status"
        else:
            return False
        if key != active_key(config) or mid in config.get("removed_cards", []):
            return False
        if remember(config, cid, mid, key, kind):
            await self.persist_config()
        if locked(config):
            await self.remove_display(guild_id, cid, mid, data)
            return True
        return False

    async def track_latest_guild_boss_message(self, guild_id: int, channel_id: int, message_id: int, data: dict[str, Any]) -> None:
        if not self.is_boss_tracking_enabled(guild_id) or not is_guild_boss_status(data):
            return

        ticket_tracker = self.bot.get_cog("TicketTracker")
        queue_snapshot_data = getattr(ticket_tracker, "queue_boss_snapshot_data", None)
        if callable(queue_snapshot_data):
            queue_snapshot_data(guild_id, channel_id, message_id, data)

        config = self.cooldown_config.setdefault(str(guild_id), {})
        old_id = int(config.get("active_boss_message_id") or 0)
        old_channel_id = int(config.get("active_boss_channel_id") or 0)
        if old_id and message_id < old_id:
            if remember(config, channel_id, message_id, status_key(data), "status"):
                await self.persist_config()
            if locked(config) and status_key(data) == active_key(config):
                await self.remove_display(guild_id, channel_id, message_id, data)
            if message_id in active_boss_message_ids(config) and detect_boss_outcome(extract_all_text_from_raw(data)):
                await self.maybe_handle_outcome(guild_id, message_id, data)
            return

        status_text = extract_all_text_from_raw(data)
        lifetime_match = re.search(r"\b(\d[\d,]*)[\s*`]*defeated\b(?! by)", status_text, re.I)
        lifetime_changed = False
        if lifetime_match:
            lifetime = int(lifetime_match.group(1).replace(",", "") or 0)
            if lifetime > int(config.get("owo_lifetime_defeated") or 0):
                config["owo_lifetime_defeated"] = lifetime
                lifetime_changed = True
        outcome = detect_boss_outcome(status_text)
        if outcome is not None:
            if lifetime_changed:
                await self.persist_config()
            # A completed status may be a newer replacement message. Let the
            # outcome handler apply the correct rule from OwO's timestamp: five
            # minutes after defeat, or immediate readiness after escape.
            await self.maybe_handle_outcome(guild_id, message_id, data)
            return

        now = int(time.time())
        expiry = extract_future_boss_expiry(data, now)
        previous_expiry = int(config.get("active_boss_expires_at") or 0)
        last_boss_key = int(config.get("last_boss_key") or 0)
        last_result = str(config.get("last_result") or "")

        # Ignore late active cards belonging to a boss whose defeat/escape was
        # already processed. Without this guard, an old status edit can make
        # `H boss cd` incorrectly report an active boss again.
        if (
            expiry
            and expiry == last_boss_key
            and last_result in {"defeated", "escaped", "ready"}
        ):
            if not should_reactivate_completed_boss(
                config,
                data,
                message_id,
                now,
            ):
                logger.info(
                    "Ignored late active card %s for completed guild %s boss %s",
                    message_id,
                    guild_id,
                    expiry,
                )
                return
            logger.warning(
                "Reactivating guild %s boss %s from newer authoritative active "
                "card %s after a completed-state mismatch",
                guild_id,
                expiry,
                message_id,
            )
            repair_false_completed_boss_state(config)

        if expiry and expiry <= now:
            await self.finish_boss_escape(
                guild_id,
                message_id,
                expiry,
                boss_key=expiry,
            )
            return
        if previous_expiry and expiry and expiry < previous_expiry:
            return
        if config.get("boss_lock") and not status_key(data):
            return
        is_new_boss = bool(expiry and expiry != previous_expiry)
        known_message_ids = [] if is_new_boss else active_boss_message_ids(config)
        if message_id not in known_message_ids:
            known_message_ids.append(message_id)
        # A guild can expose the same boss card in several channels. Keep enough
        # identities for legitimate edits while bounding persisted state.
        known_message_ids = known_message_ids[-50:]
        tracking_changed = (
            old_id != message_id
            or old_channel_id != channel_id
            or bool(expiry and expiry != previous_expiry)
            or known_message_ids != active_boss_message_ids(config)
        )

        config["active_boss_channel_id"] = channel_id
        config["active_boss_message_id"] = message_id
        config["active_boss_message_ids"] = known_message_ids
        config.pop("active_boss_unverified", None)
        if is_new_boss or not int(config.get("active_boss_first_seen_at") or 0):
            config["active_boss_first_seen_at"] = now
        if expiry:
            config["active_boss_expires_at"] = expiry

        # A newly active boss supersedes any stale ready/cooldown state.
        prior_notices = config.get("lock_notices", {}) if is_new_boss else {}
        if is_new_boss:
            new_occurrence(config)
            config["cooldown_end"] = 0
            config["last_result"] = "active"
            config["boss_decision"] = "pending"
            config.pop("boss_decision_by", None)
            config.pop("boss_decision_at", None)
            config.pop("sticky_custom_text", None)
            config.pop("decision_message_id", None)
            config.pop("fighter_role_pinged_boss_key", None)
            config.pop("fighter_roles_pinged_boss_key", None)
            old_task = self.cooldown_tasks.pop(guild_id, None)
            if old_task:
                old_task.cancel()

        added = remember(config, channel_id, message_id, status_key(data), "status")
        if tracking_changed or is_new_boss or added or lifetime_changed:
            await self.persist_config()
        if prior_notices:
            await self.retire_notices(guild_id, prior_notices)
        if expiry and config.get("active_boss_expires_at") != expiry:
            return
        self.start_guild_boss_watcher(guild_id)

        if tracking_changed:
            logger.info(
                "Tracking guild %s boss message %s in channel %s%s",
                guild_id,
                message_id,
                channel_id,
                f"; escapes at {expiry}" if expiry else "",
            )

        if locked(config) and status_key(data) == active_key(config):
            await self.remove_display(guild_id, channel_id, message_id, data)
        notification_cog = self.bot.get_cog("BossNotifications")
        handle_active_boss = getattr(notification_cog, "handle_active_boss", None)
        if expiry and callable(handle_active_boss):
            try:
                await handle_active_boss(
                    guild_id,
                    channel_id,
                    message_id,
                    expiry,
                    data,
                )
            except Exception:
                logger.exception(
                    "Could not process reward notifications for guild %s boss %s",
                    guild_id,
                    expiry,
                )

        if (is_new_boss and active_key(config) == expiry and not locked(config)
                and int(config.get("announced_boss_expires_at") or 0) != expiry):
            config["announced_boss_expires_at"] = expiry
            await self.persist_config()
            await self.send_new_boss_message(guild_id, expiry)

    def restore_guild_boss_watchers(self) -> None:
        for guild_key, config in self.cooldown_config.items():
            if self.is_boss_tracking_enabled(int(guild_key)) and config.get("active_boss_channel_id") and config.get("active_boss_message_id"):
                self.start_guild_boss_watcher(int(guild_key))

    def start_guild_boss_watcher(self, guild_id: int) -> None:
        existing = self.guild_boss_watch_tasks.get(guild_id)
        if existing and not existing.done():
            return
        self.guild_boss_watch_tasks[guild_id] = asyncio.create_task(self.watch_latest_guild_boss(guild_id))

    async def watch_latest_guild_boss(self, guild_id: int) -> None:
        try:
            # Restored guilds otherwise begin polling in the same millisecond. A
            # small deterministic stagger spreads those first requests out.
            await asyncio.sleep((guild_id % 30) * 0.5)
            while True:
                config = self.cooldown_config.get(str(guild_id), {})
                channel_id = int(config.get("active_boss_channel_id") or 0)
                message_id = int(config.get("active_boss_message_id") or 0)
                if not channel_id or not message_id:
                    return
                if message_id in config.get("removed_cards", []):
                    remaining = int(config.get("active_boss_expires_at") or 0) - time.time()
                    if remaining <= 0:
                        expiry = int(config.get("active_boss_expires_at") or 0)
                        if expiry:
                            await self.finish_boss_escape(guild_id, message_id, expiry, boss_key=expiry)
                        return
                    await asyncio.sleep(min(remaining, 15))
                    continue
                data = await self.fetch_guild_boss_message(
                    guild_id,
                    channel_id,
                    message_id,
                )

                if not data:
                    # OwO status cards can be deleted or replaced. Do not keep
                    # requesting a missing message every fallback cycle. Pause REST
                    # polling while gateway events remain able to replace the
                    # tracked ID, and fall back to the stored escape timestamp.
                    logger.info(
                        "Tracked guild %s boss message %s is unavailable; "
                        "pausing REST polling until replacement or expiry",
                        guild_id,
                        message_id,
                    )
                    while True:
                        await asyncio.sleep(BOSS_WATCH_INTERVAL_SECONDS)
                        current_config = self.cooldown_config.get(str(guild_id), {})
                        current_message_id = int(
                            current_config.get("active_boss_message_id") or 0
                        )
                        if not current_message_id:
                            return
                        if current_message_id != message_id:
                            break
                        expiry = int(
                            current_config.get("active_boss_expires_at") or 0
                        )
                        if expiry and expiry <= int(time.time()):
                            await self.finish_boss_escape(
                                guild_id,
                                message_id,
                                expiry,
                                boss_key=expiry,
                            )
                            return
                    continue

                if int((data.get("author") or {}).get("id", 0)) == OWO_BOT_ID:
                    await self.track_latest_guild_boss_message(
                        guild_id,
                        channel_id,
                        message_id,
                        data,
                    )
                    config = self.cooldown_config.get(str(guild_id), {})
                    if not config.get("active_boss_message_id"):
                        return
                    if self.has_recent_generated_boss_command(guild_id) and not self.get_boss_hp_refresh_lock(guild_id).locked():
                        await self.refresh_generated_boss_command_from_logs(guild_id, channel_id, message_id, data)

                    # If OwO has not edited the card yet, the stored future expiry
                    # still gives us an authoritative escape time. Mark the guild
                    # ready immediately at that time instead of waiting for another
                    # user to request the boss status.
                    expiry = int(config.get("active_boss_expires_at") or 0)
                    if expiry and expiry <= int(time.time()):
                        await self.finish_boss_escape(
                            guild_id,
                            message_id,
                            expiry,
                            boss_key=expiry,
                        )
                        return
                await asyncio.sleep(BOSS_WATCH_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            return
        finally:
            current = self.guild_boss_watch_tasks.get(guild_id)
            if current is asyncio.current_task():
                self.guild_boss_watch_tasks.pop(guild_id, None)

    # ── Gateway listeners ──────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        try:
            if message.guild and getattr(message, "channel", None):
                config = self.cooldown_config.get(str(message.guild.id), {})
                if config.get("boss_lock") and message.channel.id == config.get("channel_id"):
                    row = config.get("lock_notices", {}).get(str(message.channel.id))
                    if row and message.id > row["id"] and not message.author.bot:
                        row["chat"] = min(NOTICE_DEPTH, row.get("chat", 0) + 1)
            # Human trigger: helper commands and configured OwO boss-inventory forms.
            if not message.author.bot:
                if message.guild:
                    started = time.perf_counter()
                    helper_prefix = await get_guild_helper_prefix(message.guild.id)
                    prefix_argument = parse_helper_command_argument(
                        message.content or "",
                        helper_prefix,
                        {"h prefix", "hprefix"},
                    )
                    if prefix_argument is not None:
                        await self.handle_helper_prefix_message(message, prefix_argument)
                        return

                    for action in ("lock", "unlock"):
                        if matches_helper_command(message.content, helper_prefix, {"hboss" + action}):
                            await self.lock_command(message, action == "unlock")
                            return

                    decision = parse_boss_decision_command(
                        message.content or "",
                        helper_prefix,
                    )
                    if decision is not None:
                        await self.handle_boss_decision_message(message, decision)
                        return

                    sticky_action = parse_boss_sticky_command(
                        message.content or "",
                        helper_prefix,
                    )
                    if sticky_action is not None:
                        await self.handle_boss_sticky_command(message, sticky_action)
                        return

                    if is_prefix_help_trigger(message.content, helper_prefix):
                        await self.send_prefix_help(message)
                        logger.info("Help sent help_ms=%.1f", 1000 * (time.perf_counter() - started))
                        return

                    if is_prefix_setup_trigger(message.content, helper_prefix):
                        await self.send_prefix_setup_guide(message)
                        return

                    if is_prefix_cooldown_trigger(message.content, helper_prefix):
                        await self.send_prefix_cooldown_status(message)
                        return

                    if is_prefix_boss_report_trigger(message.content, helper_prefix):
                        await self.send_latest_boss_report(message)
                        return
                    if matches_helper_command(message.content, helper_prefix, PREFIX_BOSS_LEADERBOARD_TRIGGERS):
                        view = BossLeaderboardView(self, message.guild.id, message.author.id, True)
                        await safe_reply(
                            message, embed=await view.render(),
                            view=view, mention_author=False, allowed_mentions=discord.AllowedMentions.none(),
                        )
                        return

                    if is_possible_owo_prefixed_command(message.content or "", BOSS_TRIGGER_SUFFIXES) and (
                        is_boss_trigger(message.content, owo_prefix := await get_guild_owo_prefix(message.guild.id))
                    ):
                        if len(active_sessions) >= 256:
                            for cid, pending in list(active_sessions.items()):
                                if pending.expired:
                                    active_sessions.pop(cid, None)
                        if len(active_sessions) >= 4096 and message.channel.id not in active_sessions:
                            await safe_reply(message, "Boss readers are busy. Retry shortly.", mention_author=False)
                            return
                        active_sessions[message.channel.id] = BossSession(
                            user_id=message.author.id,
                            channel_id=message.channel.id,
                        )
                        active_sessions[message.channel.id].trigger_id = getattr(message, "id", 0)
                        active_sessions[message.channel.id].expiry = active_key(
                            self.cooldown_config.get(str(message.guild.id), {})
                        )
                        logger.info(
                            "Boss reader armed command_ms=%.1f", 1000 * (time.perf_counter() - started),
                        )

                    if self.should_refresh_boss_sticky_on_message(message):
                        self.queue_boss_sticky_refresh(message.guild.id)
                return

            if message.author.id != OWO_BOT_ID or message.guild is None:
                return

            event_gid, event_mid = message.guild.id, message.id
            session = active_sessions.get(message.channel.id)
            generator_needed = bool(session and not session.expired and session.owo_message_id in (None, message.id))
            cooldown_gateway_needed = self.should_inspect_guild_boss_gateway(
                message.guild.id
            )
            command_refresh_available = self.has_recent_generated_boss_command(
                message.guild.id
            )
            # Index active cards even on servers without an alert channel.

            # Message-create events already contain Components V2. Build raw-like
            # data locally rather than GETting every OwO response from Discord.
            data = message_to_raw_data(message)

            guild_boss_status = is_guild_boss_status(data)
            if cooldown_gateway_needed and guild_boss_status:
                await self.track_latest_guild_boss_message(
                    message.guild.id, message.channel.id, message.id, data
                )

            if guild_boss_status and not cooldown_gateway_needed:
                await self.observe_display(message.guild.id, message.channel.id, message.id, data)
            if command_refresh_available and guild_boss_status:
                await self.refresh_generated_boss_command_from_logs(
                    message.guild.id,
                    message.channel.id,
                    message.id,
                    data,
                )

            if generator_needed and not guild_boss_status:
                if message.id <= session.trigger_id:
                    return
                boss_title, description = extract_boss_from_raw(data)
                page_number = extract_boss_page_number(data)

                # Older discord.py builds may not expose every Components V2 field
                # on Message. Fall back to one REST fetch only for an explicitly
                # armed three-page generator session, never for general grinding.
                if not boss_title or page_number is None:
                    if not boss_title and not page_number and (data.get("content") or data.get("embeds") or data.get("components")):
                        return
                    fetched = await self.fetch_guild_boss_message(
                        message.guild.id, message.channel.id, message.id
                    )
                    if fetched:
                        data = fetched
                        boss_title, description = extract_boss_from_raw(data)
                        page_number = extract_boss_page_number(data)

                if boss_title:
                    await self.capture_inventory(event_gid, event_mid, data, session, boss_title, description, page_number)

        except Exception as exc:
            logger.exception("Unhandled error in on_message: %s", exc)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        self.mark_missing_sticky(payload.guild_id, payload.channel_id, {payload.message_id})

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent) -> None:
        self.mark_missing_sticky(payload.guild_id, payload.channel_id, payload.message_ids)

    def mark_missing_sticky(self, guild_id, channel_id, deleted):
        config = self.cooldown_config.get(str(guild_id), {})
        if locked(config) and channel_id == config.get("channel_id"):
            row = config.get("lock_notices", {}).get(str(channel_id))
            if row and row["id"] in deleted:
                # Confirm absence on the next maintenance pass, not inside the gateway event.
                row["checked"] = 0

    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent) -> None:
        try:
            if payload.guild_id is None:
                return

            partial_data = dict(payload.data)
            event_gid, event_mid = payload.guild_id, payload.message_id
            cached = getattr(payload, "cached_message", None)
            if cached and cached.author.id != OWO_BOT_ID:
                return
            session = active_sessions.get(payload.channel_id)
            generator_needed = bool(session and not session.expired and session.owo_message_id in (None, payload.message_id))
            if int((partial_data.get("author") or {}).get("id") or 0) not in (0, OWO_BOT_ID):
                return
            cooldown_gateway_needed = self.should_inspect_guild_boss_gateway(
                payload.guild_id
            )
            command_refresh_needed = self.should_refresh_generated_boss_command(
                payload.guild_id,
                payload.message_id,
                partial_data,
            )
            if (
                not generator_needed
                and not cooldown_gateway_needed
                and not command_refresh_needed and not status_key(partial_data)
            ):
                return

            # Discord edit events may contain only the changed Components V2
            # fragment. Never let a partial payload finish a known active boss:
            # fetch that exact card first. Unrelated edits remain request-free.
            data = partial_data
            known_active = (
                self.is_known_active_boss_message(
                    payload.guild_id,
                    payload.message_id,
                )
                if cooldown_gateway_needed
                else False
            )
            author_id = int((partial_data.get("author") or {}).get("id", 0) or 0)
            complete_gateway_payload = bool(
                author_id == OWO_BOT_ID
                and is_guild_boss_status(partial_data)
                and (
                    is_explicit_active_boss_status(partial_data)
                    or detect_boss_outcome(
                        extract_all_text_from_raw(partial_data)
                    )
                    is not None
                )
            )
            if complete_gateway_payload or (
                generator_needed and author_id == OWO_BOT_ID and extract_boss_page_number(data)
                and extract_boss_from_raw(data)[0] and extract_media_urls(data)
            ):
                self.remember_guild_boss_message(
                    payload.channel_id,
                    payload.message_id,
                    partial_data,
                    edit_version=str(
                        partial_data.get("edited_timestamp") or ""
                    ),
                )
            elif known_active or generator_needed or command_refresh_needed:
                if (not known_active and not command_refresh_needed and session and not session.owo_message_id
                        and not extract_boss_page_number(data) and not extract_boss_from_raw(data)[0]
                        and not extract_media_urls(data)):
                    return
                fetched = await self.fetch_guild_boss_message(
                    payload.guild_id,
                    payload.channel_id,
                    payload.message_id,
                    edit_version=str(
                        partial_data.get("edited_timestamp") or ""
                    ),
                )
                if not fetched:
                    return
                data = fetched

            if cooldown_gateway_needed:
                author_id = int((data.get("author") or {}).get("id", 0) or 0)
                tracked = self.is_tracked_boss_message(
                    payload.guild_id, payload.channel_id, payload.message_id
                )
                if (tracked or author_id == OWO_BOT_ID) and is_guild_boss_status(data):
                    await self.track_latest_guild_boss_message(
                        payload.guild_id,
                        payload.channel_id,
                        payload.message_id,
                        data,
                    )

            if not cooldown_gateway_needed and is_guild_boss_status(data):
                await self.observe_display(payload.guild_id, payload.channel_id, payload.message_id, data)
            if (
                command_refresh_needed
                and int((data.get("author") or {}).get("id", 0) or 0) == OWO_BOT_ID
                and is_guild_boss_status(data)
            ):
                await self.refresh_generated_boss_command_from_logs(
                    payload.guild_id,
                    payload.channel_id,
                    payload.message_id,
                    data,
                )

            # Page navigation edits are intentionally fetched because the user has
            # explicitly armed a short generator session. This is a tiny, bounded
            # request count and is unrelated to server-wide grinding traffic.
            if generator_needed and payload.message_id > session.trigger_id and not is_guild_boss_status(data):
                if int((data.get("author") or {}).get("id", 0)) != OWO_BOT_ID:
                    return

                boss_title, description = extract_boss_from_raw(data)
                if boss_title:
                    page_number = extract_boss_page_number(data)
                    await self.capture_inventory(event_gid, event_mid, data, session, boss_title, description, page_number)

        except Exception as exc:
            logger.exception("Unhandled error in on_raw_message_edit: %s", exc)

    # ── Generator result ───────────────────────────────────────

    async def finish_generator(self, channel: discord.abc.Messageable, session: BossSession) -> None:
        if active_sessions.get(session.channel_id) is not session:
            return
        active_sessions.pop(session.channel_id, None)

        blocks: list[str] = []
        missing_pages: list[int] = []
        for page_number in (1, 2, 3):
            text = session.page_texts.get(page_number)
            if not text:
                missing_pages.append(page_number)
                continue
            found = split_boss_blocks(text)
            if found:
                blocks.append(found[0])
            else:
                missing_pages.append(page_number)

        if missing_pages or len(blocks) != 3:
            missing_text = ", ".join(f"{page}/3" for page in missing_pages) or "unknown"
            guild_id = int(getattr(getattr(channel, "guild", None), "id", 0) or 0)
            owo_prefix = await get_guild_owo_prefix(guild_id)
            await channel.send(
                f"⚠️ I could not capture every boss page. Missing: **{missing_text}**. "
                f"Run `owo boss i` or `{owo_command(owo_prefix, 'boss i')}` again and open all three pages."
            )
            return

        try:
            # Both bosses and HP values are always emitted in OwO's 1/3 → 2/3 → 3/3 order.
            boss_results = [parse_boss(block) for block in blocks]
            hp_values = [session.hp_by_page.get(page) for page in (1, 2, 3)]
        except Exception as exc:
            await channel.send(f"❌ I could not build the boss command: `{exc}`")
            return

        # Send the command as normal message content rather than inside an embed.
        # Inline code in a regular message is much easier to copy on Discord mobile.
        maxima = [session.max_by_page.get(i) for i in (1, 2, 3)]
        unknown = [i for i in (1, 2, 3) if i not in session.hp_by_page]
        guild_id = int(getattr(getattr(channel, "guild", None), "id", 0) or 0)
        if guild_id:
            config = self.cooldown_config.setdefault(str(guild_id), {})
            active = int(config.get("active_boss_expires_at") or 0)
            if locked(config) and (session.expiry != active or len(session.titles) != 3):
                return  # Never displace a verified command with an unbound reader.
            if session.expiry and (active != session.expiry or active <= time.time()):
                return
            same = bool(session.expiry and active == session.expiry == config.get("generated_boss_bound_expiry"))
            captured_ms = max(session.started_ms, *session.hp_versions.values()) if session.hp_versions else session.started_ms
            if same and config.get("generated_boss_capture_ms", 0) > session.started_ms:
                return
            if same and config.get("blueprint_titles") and config.get("blueprint_verified_expiry") == active:
                if session.titles != config["blueprint_titles"]:
                    await channel.send("Boss pages changed. Show a fresh OwO boss status and try again.")
                    return
            if same:
                previous = config.get("generated_boss_max_hp") or [None] * 3
                if any(old and new and old != new for old, new in zip(previous, maxima)):
                    await channel.send("Conflicting maximum HP. Show a fresh boss status and retry all three pages.")
                    return
                maxima = [previous[i] or maxima[i] for i in range(3)]
                for i in (1, 2, 3):
                    newer_log = config.get("generated_boss_log_date_ms", 0) >= max(
                        session.started_ms, session.hp_versions.get(i, 0)
                    )
                    if newer_log and config.get("generated_boss_hp") and i not in config.get("generated_boss_unknown", []):
                        hp_values[i-1] = str(config["generated_boss_hp"][i-1])
                        if i in unknown:
                            unknown.remove(i)
        if unknown or not all(maxima):
            await channel.send(HP_RETRY)
            return
        try:
            command, warnings = build_command(boss_results, hp_values, maxima)
        except (ValueError, TypeError):
            await channel.send(HP_RETRY)
            return
        if guild_id:
            if session.expiry and session.expiry == active_key(config) and len(session.titles) == 3:
                config["blueprint_verified_expiry"] = session.expiry
                config["blueprint_titles"] = session.titles
            else:
                config.pop("blueprint_verified_expiry", None)
            config["generated_boss_capture_ms"] = captured_ms
            config["generated_boss_max_hp"] = maxima
            config["generated_boss_unknown"] = unknown
            config["generated_boss_command"] = command
            config["generated_boss_hp"] = [int(value) for value in hp_values]
            config["generated_boss_created_at"] = int(time.time())
            if not same:
                config["generated_boss_log_date_ms"] = 0
                config.pop("generated_boss_log_uuid", None)
                config["generated_boss_replies"] = {}
            active_expiry = int(config.get("active_boss_expires_at") or 0)
            if (
                session.expiry == active_expiry and active_expiry > int(time.time())
                and str(config.get("last_result") or "active") == "active"
            ):
                config["generated_boss_bound_expiry"] = active_expiry
                active_message_id = int(config.get("active_boss_message_id") or 0)
                active_channel_id = int(config.get("active_boss_channel_id") or 0)
                if active_message_id and active_channel_id:
                    config["generated_boss_latest_status_message_id"] = active_message_id
                    config["generated_boss_latest_status_channel_id"] = active_channel_id
            else:
                config.pop("generated_boss_bound_expiry", None)
                config.pop("generated_boss_latest_status_message_id", None)
                config.pop("generated_boss_latest_status_channel_id", None)
            await self.persist_config()
        if guild_id and session.expiry and session.expiry != active_key(config):
            return
        if guild_id and locked(config):
            posted = await self.refresh_lock_sticky(guild_id, config)
            if posted and channel.id == config.get("channel_id"):
                return
        sent = await channel.send(format_blueprint(command, maxima, unknown), allowed_mentions=discord.AllowedMentions.none())
        if guild_id and session.expiry and session.owo_message_id and getattr(sent, "id", None):
            if session.owo_message_id in config.get("removed_cards", []):
                await sent.delete()
                return
            if str(session.owo_message_id) in config.get("boss_cards", {}):
                config.setdefault("inventory_replies", {})[str(session.owo_message_id)] = sent.id
                await self.persist_config()
        if warnings:
            logger.warning("Boss parser flagged %d fields", len(warnings))
        logger.info(
            "Generated boss command for user %s in channel %s with HP %s",
            session.user_id,
            session.channel_id,
            ",".join(hp_values),
        )

    # ── Cooldown detection / persistence ───────────────────────

    def is_cooldown_configured(self, guild_id: int) -> bool:
        config = self.cooldown_config.get(str(guild_id), {})
        return bool(config.get("channel_id"))

    def is_boss_tracking_enabled(self, guild_id: int) -> bool:
        if self.is_cooldown_configured(guild_id) or locked(self.cooldown_config.get(str(guild_id), {})):
            return True
        get_cog = getattr(self.bot, "get_cog", None)
        notification_cog = get_cog("BossNotifications") if callable(get_cog) else None
        has_subscribers = getattr(notification_cog, "has_guild_subscribers", None)
        return bool(callable(has_subscribers) and has_subscribers(guild_id))

    async def maybe_handle_outcome(
        self,
        guild_id: int,
        source_message_id: int,
        data: dict[str, Any],
    ) -> None:
        message_key = (guild_id, source_message_id)
        if message_key in self.processed_outcome_messages:
            return

        outcome = detect_boss_outcome(extract_all_text_from_raw(data))
        if outcome is None:
            return

        config = self.cooldown_config.get(str(guild_id), {})
        now = int(time.time())
        explicit_timestamps = [
            value
            for value in extract_discord_timestamps(data)
            if value <= now + BOSS_OUTCOME_WINDOW_SKEW_SECONDS
        ]
        explicit_event_time = max(explicit_timestamps) if explicit_timestamps else None
        if not is_authoritative_boss_outcome_source(
            config,
            source_message_id,
            outcome_timestamp=explicit_event_time,
            now=now,
        ):
            logger.warning(
                "Ignored untracked %s result message %s for guild %s; "
                "it did not match the current boss lifetime "
                "(first=%s expiry=%s event=%s active=%s)",
                outcome,
                source_message_id,
                guild_id,
                config.get("active_boss_first_seen_at"),
                config.get("active_boss_expires_at"),
                explicit_event_time,
                config.get("active_boss_message_id"),
            )
            return

        event_time = extract_relevant_timestamp(data, now) or now

        # The tracked escape timestamp is a stable identity for the current boss.
        # OwO can publish/edit more than one result message for the same boss, and
        # those messages do not always expose exactly the same result timestamp.
        boss_key = int(config.get("active_boss_expires_at") or 0) or event_time

        if outcome == "escaped":
            await self.finish_boss_escape(
                guild_id,
                source_message_id,
                event_time,
                boss_key=boss_key,
                **({"verified": True} if config.get("moderated_expiry") == boss_key else {}),
            )
        else:
            await self.start_defeat_cooldown(
                guild_id,
                source_message_id,
                event_time,
                boss_key=boss_key,
            )

    def claim_boss_outcome(
        self,
        guild_id: int,
        source_message_id: int,
        outcome: str,
        event_time: int,
        boss_key: int,
    ) -> tuple[dict[str, Any], int] | None:
        """Deduplicate an outcome, clear the active boss, and persist its result."""
        message_key = (guild_id, source_message_id)
        config = self.cooldown_config.setdefault(str(guild_id), {})
        now = int(time.time())

        if int(config.get("last_source_message_id") or 0) == source_message_id:
            self.processed_outcome_messages.add(message_key)
            return None

        previous_boss_key = int(config.get("last_boss_key") or 0)
        if boss_key and previous_boss_key == boss_key:
            self.processed_outcome_messages.add(message_key)
            logger.info(
                "Ignored duplicate %s result for guild %s boss key %s",
                outcome,
                guild_id,
                boss_key,
            )
            return None

        # If a new boss appeared while an older result was settling, never clear
        # or announce the stale result over the newer active boss.
        current_boss_key = int(config.get("active_boss_expires_at") or 0)
        if current_boss_key and boss_key and current_boss_key != boss_key:
            self.processed_outcome_messages.add(message_key)
            logger.info(
                "Ignored stale %s result for guild %s boss key %s; current key is %s",
                outcome,
                guild_id,
                boss_key,
                current_boss_key,
            )
            return None

        # OwO can publish the same result through more than one replacement
        # message. Deduplicate only the same outcome at essentially the same event
        # time. Do not use a global time lock: after an escape, a new boss may
        # appear immediately and could legitimately end within a few seconds.
        previous_outcome = str(config.get("last_result") or "")
        previous_event_time = int(config.get("last_outcome_event_time") or 0)
        if (
            previous_outcome == outcome
            and previous_event_time
            and abs(event_time - previous_event_time) <= OUTCOME_DEDUP_SECONDS
        ):
            self.processed_outcome_messages.add(message_key)
            return None

        self.processed_outcome_messages.add(message_key)
        if len(self.processed_outcome_messages) > 2000:
            self.processed_outcome_messages.clear()
            self.processed_outcome_messages.add(message_key)

        new_occurrence(config)
        config["last_result"] = outcome
        config["last_detected_at"] = now
        config["last_outcome_event_time"] = event_time
        config["last_source_message_id"] = source_message_id
        config["last_boss_key"] = boss_key
        config.pop("message_id", None)
        config.pop("active_boss_channel_id", None)
        config.pop("active_boss_message_id", None)
        config.pop("active_boss_message_ids", None)
        config.pop("active_boss_first_seen_at", None)
        config.pop("active_boss_expires_at", None)
        config.pop("active_boss_unverified", None)

        watcher = self.guild_boss_watch_tasks.get(guild_id)
        if watcher and watcher is not asyncio.current_task():
            watcher.cancel()

        return config, now

    async def start_defeat_cooldown(
        self,
        guild_id: int,
        source_message_id: int,
        event_time: int,
        *,
        boss_key: int | None = None,
    ) -> None:
        """Start the five-minute cooldown that follows a defeated guild boss."""
        # OwO can emit several edits/replacement messages almost simultaneously.
        # Let that burst settle, then serialize the final outcome per guild.
        await asyncio.sleep(OUTCOME_SETTLE_SECONDS)
        async with self.get_guild_boss_outcome_lock(guild_id):
            effective_boss_key = int(boss_key or 0) or event_time
            prior_notices = self.cooldown_config.get(str(guild_id), {}).get("lock_notices", {})
            claimed = self.claim_boss_outcome(
                guild_id,
                source_message_id,
                "defeated",
                event_time,
                effective_boss_key,
            )
            if claimed is None:
                return

            config, now = claimed
            cooldown_end = event_time + BOSS_COOLDOWN_SECONDS
            config["cooldown_end"] = cooldown_end
            await self.persist_config()
            if prior_notices:
                await self.retire_notices(guild_id, prior_notices)

            # Ignore an old result whose five-minute defeat cooldown already ended.
            if cooldown_end <= now:
                config["cooldown_end"] = 0
                config["last_result"] = "ready"
                await self.persist_config()
                logger.info("Ignored old defeated result from %s", event_time)
                return

            logger.info(
                "Guild %s boss defeated; cooldown ends at %s",
                guild_id,
                cooldown_end,
            )
            notification_cog = self.bot.get_cog("BossNotifications")
            handle_boss_outcome = getattr(
                notification_cog, "handle_boss_outcome", None
            )
            if callable(handle_boss_outcome):
                try:
                    await handle_boss_outcome(
                        guild_id,
                        effective_boss_key,
                        "defeated",
                        event_time,
                    )
                except Exception:
                    logger.exception(
                        "Could not process defeat notifications for guild %s boss %s",
                        guild_id,
                        effective_boss_key,
                    )
            await self.record_boss_report_outcome(guild_id, "defeated", event_time)
            await self.clear_boss_decision_message(guild_id)
            await self.send_boss_outcome_marker(guild_id, "defeated")
            await self.send_cooldown_started_message(guild_id)
            self.schedule_ready_update(guild_id, cooldown_end)

    async def expire_unresolved(self, guild_id, key):
        async with self.get_guild_boss_outcome_lock(guild_id):
            config = self.cooldown_config.get(str(guild_id), {})
            if not key or key != config.get("active_boss_expires_at") or key > time.time():
                return
            notices = config.get("lock_notices", {})
            new_occurrence(config)
            self.clear_active_boss_tracking(guild_id, "no verified outcome after moderation")
            config.update(last_result="unresolved", last_boss_key=key, cooldown_end=0)
            await self.persist_config()
            await self.retire_rule(guild_id, config)
            await self.retire_notices(guild_id, notices)

    async def finish_boss_escape(
        self,
        guild_id: int,
        source_message_id: int,
        event_time: int,
        *,
        boss_key: int | None = None,
        verified: bool = False,
    ) -> None:
        """Mark the guild ready immediately because escapes have no cooldown."""
        config = self.cooldown_config.get(str(guild_id), {})
        if boss_key and config.get("moderated_expiry") == boss_key and not verified:
            await self.expire_unresolved(guild_id, boss_key)
            return
        # Wait briefly for OwO's edit burst to settle, then let exactly one task
        # claim and announce this boss outcome.
        await asyncio.sleep(OUTCOME_SETTLE_SECONDS)
        async with self.get_guild_boss_outcome_lock(guild_id):
            effective_boss_key = int(boss_key or 0) or event_time
            prior_notices = self.cooldown_config.get(str(guild_id), {}).get("lock_notices", {})
            claimed = self.claim_boss_outcome(
                guild_id,
                source_message_id,
                "escaped",
                event_time,
                effective_boss_key,
            )
            if claimed is None:
                return

            config, now = claimed
            config["cooldown_end"] = 0

            old_task = self.cooldown_tasks.pop(guild_id, None)
            if old_task:
                old_task.cancel()

            await self.persist_config()

            if prior_notices:
                await self.retire_notices(guild_id, prior_notices)
            # Do not publish a fresh alert for a very old escaped card encountered
            # during history restoration or after a long offline period.
            if now - event_time > BOSS_COOLDOWN_SECONDS:
                logger.info("Ignored old escaped result from %s", event_time)
                return

            logger.info(
                "Guild %s boss escaped at %s; no cooldown applies",
                guild_id,
                event_time,
            )
            notification_cog = self.bot.get_cog("BossNotifications")
            handle_boss_outcome = getattr(
                notification_cog, "handle_boss_outcome", None
            )
            if callable(handle_boss_outcome):
                try:
                    await handle_boss_outcome(
                        guild_id,
                        effective_boss_key,
                        "escaped",
                        event_time,
                    )
                except Exception:
                    logger.exception(
                        "Could not process escape notifications for guild %s boss %s",
                        guild_id,
                        effective_boss_key,
                    )
            await self.record_boss_report_outcome(guild_id, "escaped", event_time)
            await self.clear_boss_decision_message(guild_id)
            await self.send_boss_outcome_marker(guild_id, "escaped")
            await self.send_escape_ready_message(guild_id)

    def schedule_ready_update(self, guild_id: int, cooldown_end: int) -> None:
        old_task = self.cooldown_tasks.pop(guild_id, None)
        if old_task:
            old_task.cancel()
        self.cooldown_tasks[guild_id] = asyncio.create_task(
            self.finish_cooldown_when_ready(guild_id, cooldown_end)
        )

    async def finish_cooldown_when_ready(self, guild_id: int, expected_end: int) -> None:
        try:
            await asyncio.sleep(max(0, expected_end - time.time()))
            config = self.cooldown_config.get(str(guild_id), {})
            if int(config.get("cooldown_end") or 0) != expected_end:
                return

            config["cooldown_end"] = 0
            config["last_result"] = "ready"
            await self.persist_config()
            await self.send_ready_message(guild_id)
        except asyncio.CancelledError:
            return
        finally:
            current = self.cooldown_tasks.get(guild_id)
            if current is asyncio.current_task():
                self.cooldown_tasks.pop(guild_id, None)

    def build_cooldown_embed(self, config: dict[str, Any]) -> discord.Embed:
        now = int(time.time())
        cooldown_end = int(config.get("cooldown_end") or 0)
        active_expiry = int(config.get("active_boss_expires_at") or 0)
        result = str(config.get("last_result") or "ready")
        unverified = bool(config.get("active_boss_unverified"))

        if cooldown_end > now:
            embed = discord.Embed(
                title=f"{self.ui_emoji('boss_defeated', '⏳')} Guild Boss Cooldown",
                description=(
                    "The guild boss was **defeated**.\n\n"
                    f"**Next boss cooldown ends:** <t:{cooldown_end}:R>\n"
                    f"**Ready at:** <t:{cooldown_end}:F>"
                ),
                color=0xFEE75C,
            )
            embed.set_footer(
                text="Discord displays the time correctly for each member's timezone."
            )
            return embed

        if config.get("active_boss_message_id") and unverified:
            if active_expiry > now:
                timing = (
                    f"\n\n**Last known escape time:** <t:{active_expiry}:R>\n"
                    f"**Exact time:** <t:{active_expiry}:F>"
                )
            else:
                timing = ""
            return discord.Embed(
                title="❔ Guild Boss Status Unconfirmed",
                description=(
                    "The last tracked OwO boss message is no longer available, so the "
                    "helper will not claim that the boss is still active. Run an OwO "
                    "boss-status command or continue grinding; the next status card will "
                    f"refresh this automatically.{timing}"
                ),
                color=0xFEE75C,
            )

        if config.get("active_boss_message_id"):
            if active_expiry > now:
                description = (
                    "A guild boss is currently active.\n\n"
                    f"**The boss will escape:** <t:{active_expiry}:R>\n"
                    f"**Escape time:** <t:{active_expiry}:F>\n\n"
                    "If the boss is defeated first, the five-minute cooldown starts "
                    "from the defeat time."
                )
            else:
                description = (
                    "A guild boss status is being tracked, but its exact escape time "
                    "is not available yet. The helper will update when OwO publishes "
                    "a complete status card."
                )
            return discord.Embed(
                title=f"{self.ui_emoji('boss_appeared', '⚔️')} Guild Boss Active",
                description=description,
                color=0x5865F2,
            )

        if result == "unresolved":
            return discord.Embed(title="Boss outcome unverified",
                                 description="The timer ended without a confirmed result. Check `owo boss`.")
        if result == "escaped":
            return discord.Embed(
                title=f"{self.ui_emoji('boss_escaped', '✅')} No Active Guild Boss",
                description=(
                    "The previous guild boss **escaped**. There is no cooldown after an "
                    "escape, and no new boss has been detected yet. Keep grinding to "
                    "spawn the next guild boss."
                ),
                color=0x57F287,
            )

        if result in {"defeated", "ready"}:
            return discord.Embed(
                title="✅ Guild Boss Ready",
                description=(
                    "There is currently no confirmed guild boss or cooldown. The previous "
                    "defeat cooldown has ended, so keep grinding to spawn a new boss."
                ),
                color=0x57F287,
            )

        return discord.Embed(
            title="✅ No Active Guild Boss",
            description=(
                "There is currently no confirmed guild boss or cooldown. Keep grinding "
                "to spawn a new guild boss."
            ),
            color=0x57F287,
        )

    async def get_configured_channel(self, guild_id: int) -> discord.TextChannel | None:
        config = self.cooldown_config.get(str(guild_id), {})
        channel_id = int(config.get("channel_id") or 0)
        if not channel_id:
            return None

        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                return None

        return channel if isinstance(channel, discord.TextChannel) else None

    async def unpin_legacy_status_message(
        self, guild_id: int, message_id: int
    ) -> None:
        """Unpin the status message created by the previous bot version."""
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            return

        try:
            message = await channel.fetch_message(message_id)
            if message.pinned:
                await message.unpin(reason="OwO cooldown tracker no longer uses pinned messages")
        except discord.NotFound:
            return
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Old status message could not be unpinned automatically: %s", exc)


    async def send_boss_outcome_marker(self, guild_id: int, outcome: str) -> None:
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            return
        marker = self.ui_emoji("boss_defeated", "HIT") if outcome == "defeated" else self.ui_emoji("boss_escaped", "SKIP")
        try:
            await channel.send(str(marker))
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send boss outcome marker: %s", exc)

    async def send_cooldown_started_message(self, guild_id: int) -> None:
        config = self.cooldown_config.get(str(guild_id))
        if not config:
            return

        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            logger.warning("Configured cooldown channel for guild %s is unavailable", guild_id)
            return

        try:
            await channel.send(embed=self.build_cooldown_embed(config))
            logger.info("Sent cooldown alert for guild %s", guild_id)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send cooldown alert: %s", exc)

    async def send_escape_ready_message(self, guild_id: int) -> None:
        """Announce that an escaped boss can be replaced immediately."""
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            logger.warning(
                "Configured cooldown channel for guild %s is unavailable", guild_id
            )
            return

        try:
            await channel.send(
                embed=discord.Embed(
                    title=f"{self.ui_emoji('boss_escaped', 'SKIP')} Guild Boss Escaped",
                    description=(
                        "The guild boss escaped. There is **no cooldown after an "
                        "escape**, so a new guild boss can appear immediately."
                    ),
                    color=0x57F287,
                )
            )
            logger.info("Sent boss-escaped ready alert for guild %s", guild_id)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send boss-escaped alert: %s", exc)

    async def send_new_boss_message(self, guild_id: int, expiry: int | None) -> None:
        """Announce a newly detected guild boss once in the configured channel."""
        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            logger.warning("Configured cooldown channel for guild %s is unavailable", guild_id)
            return

        owo_prefix = await get_guild_owo_prefix(guild_id)
        helper_prefix = await get_guild_helper_prefix(guild_id)
        appeared = self.ui_emoji("boss_appeared", "⚔️")

        description = (
            f"Use `owo boss i` or `{owo_command(owo_prefix, 'boss i')}` to let the helper "
            "read the three boss pages.\n\n"
            f"Boss helpers can use `{helper_command(helper_prefix, 'boss hit')}`, "
            f"`{helper_command(helper_prefix, 'boss skip')}`, or reply to a note with "
            f"`{helper_command(helper_prefix, 'sticky')}`.\n"
            f"Use `{helper_command(helper_prefix, 'sticky clear')}` to remove the "
            f"current sticky. Use `{helper_command(helper_prefix, 'help')}` for "
            "configuration commands."
        )
        if expiry:
            description += (
                f"\n\n**Boss escapes:** <t:{expiry}:R>\n"
                f"**Exact time:** <t:{expiry}:F>"
            )

        try:
            await channel.send(
                embed=discord.Embed(
                    title=f"{appeared} New Guild Boss Appeared",
                    description=description,
                    color=0x5865F2,
                ),
            )
            logger.info("Announced new guild boss in guild %s", guild_id)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send new-boss alert: %s", exc)

    async def send_ready_message(self, guild_id: int) -> None:
        config = self.cooldown_config.get(str(guild_id), {})
        if config.get("active_boss_message_id"):
            # A new boss is already running, so a generic "ready to spawn" alert
            # would be misleading.
            return

        channel = await self.get_configured_channel(guild_id)
        if channel is None:
            logger.warning("Configured cooldown channel for guild %s is unavailable", guild_id)
            return

        try:
            await channel.send(
                embed=discord.Embed(
                    title=f"{self.ui_emoji('boss_defeated', '✅')} Guild Boss Ready",
                    description=(
                        "The 5-minute cooldown has ended. "
                        "A new guild boss can now appear."
                    ),
                    color=0x57F287,
                )
            )
            logger.info("Sent boss-ready alert for guild %s", guild_id)
        except (discord.Forbidden, discord.HTTPException) as exc:
            logger.warning("Could not send ready alert: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BossGenerator(bot))
    bot.add_dynamic_items(BossLeaderboardControl)
