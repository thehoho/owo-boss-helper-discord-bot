"""Operator-controlled display-command blocking. Never edit a staff rule."""
import asyncio
import logging
import os
from secrets import token_hex

import discord

from .owo_prefix import get_guild_owo_prefix, normalize_owo_prefix

logger = logging.getLogger(__name__)


def enabled(guild_id, feature="BOSS_LOCK_GUILDS"):
    # Only a standalone operator-supplied wildcard enables all guilds.
    scope = os.getenv(feature, "").strip()
    return scope == "*" or str(int(guild_id)) in {s.strip() for s in scope.split(",")}


def display_pattern(prefix):
    prefix = normalize_owo_prefix(prefix)
    if not prefix:
        raise ValueError("Invalid display prefix")
    literal = "".join("\\" + c if c in ".$?+*" else c for c in prefix)
    return rf"(?i)^\s*(?:owo|{literal})\s*boss(?:\s*i)?\s*$"


class AutoModMixin:
    async def enable_rule(self, guild, config, key):
        from .boss_lock import locked
        if not (enabled(guild.id) and enabled(guild.id, "BOSS_AUTOMOD_GUILDS")
                and guild.me and guild.me.guild_permissions.manage_guild):
            return False
        async with self._rule_mutex:
            pattern = display_pattern(await get_guild_owo_prefix(guild.id))
            if config.get("helper_rule") or not locked(config) or config["boss_lock"] != key:
                return False
            # Persist intent first so startup can find an orphan even after a lost create response.
            record = {"name": f"Boss Helper {key} {token_hex(6)}", "key": key, "pattern": pattern}
            config["helper_rule"] = record
            await self.persist_config()
            if not locked(config) or config["boss_lock"] != key:
                return False
            try:
                rule = await guild.create_automod_rule(
                    name=record["name"], event_type=discord.AutoModRuleEventType.message_send,
                    trigger=discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.keyword,
                                                  regex_patterns=[pattern]),
                    actions=[discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message,
                                                       custom_message="This boss is locked. Save your tickets.")],
                    enabled=True, reason="Temporary boss display lock")
            except (discord.HTTPException, OSError, asyncio.TimeoutError):
                logger.warning("AutoMod unavailable; check temporary boss rules for guild %s", guild.id)
                return False
            record["id"] = rule.id
            await self.persist_config()
            return True

    async def retire_rule(self, guild_id, config):
        if not config.get("helper_rule"):
            return True
        async with self._rule_mutex:
            record = config.get("helper_rule")
            if not record:
                return True
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return False
            try:
                rules = await guild.fetch_automod_rules()
                for rule in rules:
                    if rule.creator_id != self.bot.user.id or rule.name != record["name"]:
                        continue
                    if record.get("id", rule.id) != rule.id or rule.trigger.regex_patterns != [record["pattern"]]:
                        logger.warning("Changed boss rule needs manual review in guild %s", guild_id)
                        return False
                    try:
                        await rule.delete(reason="Boss lock ended")
                    except discord.NotFound:
                        pass
            except (discord.HTTPException, OSError, asyncio.TimeoutError):
                logger.warning("Could not retire temporary boss rule in guild %s; retrying", guild_id)
                return False
            config.pop("helper_rule", None)
            await self.persist_config()
            return True

    async def maintain_locks(self):
        from .boss_lock import locked, clear_lock
        retry_after = {}
        while True:
            for gid, config in list(self.cooldown_config.items()):
                if not config.get("helper_rule") and not config.get("boss_lock"):
                    continue
                try:
                    guild_id = int(gid)
                    if (config.get("moderated_expiry") and config["moderated_expiry"] == config.get("active_boss_expires_at")
                            and config["moderated_expiry"] <= discord.utils.utcnow().timestamp()):
                        await self.expire_unresolved(guild_id, config["moderated_expiry"])
                    if config.get("boss_lock") and not (enabled(guild_id) and locked(config)):
                        notices = config.get("lock_notices", {})
                        clear_lock(config)
                        await self.persist_config()
                        await self.retire_notices(guild_id, notices)
                    rule = config.get("helper_rule")
                    if rule and (not enabled(guild_id, "BOSS_AUTOMOD_GUILDS")
                                 or not locked(config) or rule["key"] != config.get("boss_lock")
                                 or not rule.get("id")):
                        now = asyncio.get_running_loop().time()
                        if now >= retry_after.get(guild_id, 0):
                            if await self.retire_rule(guild_id, config):
                                retry_after.pop(guild_id, None)
                            else:
                                retry_after[guild_id] = now + 60
                except Exception:
                    logger.exception("Boss lock maintenance failed in guild %s", gid)
            await asyncio.sleep(5)
