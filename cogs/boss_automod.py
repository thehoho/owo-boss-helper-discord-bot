"""Operator-controlled display-command blocking. Never edit a staff rule."""
import asyncio
import logging
import os
from secrets import token_hex

import discord

from .owo_prefix import get_guild_owo_prefix, normalize_owo_prefix

logger = logging.getLogger(__name__)
WARNING = "This boss is locked. Save your tickets."
API_ERRORS = (discord.HTTPException, OSError, asyncio.TimeoutError)


def enabled(guild_id, feature="BOSS_LOCK_GUILDS"):
    # Only a standalone operator-supplied wildcard enables all guilds.
    scope = os.getenv(feature, "").strip()
    return scope == "*" or str(int(guild_id)) in {s.strip() for s in scope.split(",")}


def display_pattern(prefix):
    prefix = normalize_owo_prefix(prefix)
    if not prefix:
        raise ValueError("Invalid display prefix")
    literal = "".join("\\" + c if c in ".$?+*" else c for c in prefix)
    return rf"(?i)^\s*(?:owo|{literal})\s*boss\s*$"


def rule_issue(rule, record, creator_id):
    """Validate the API readback, not cached/role-resolved exemptions or the create response."""
    if (rule.id != record.get("id", rule.id) or rule.creator_id != creator_id
            or rule.name != record["name"]):
        return "rule identity mismatch; check AutoMod"
    if not rule.enabled:
        return "rule disabled; check AutoMod"
    if (rule.event_type != discord.AutoModRuleEventType.message_send
            or rule.trigger.type != discord.AutoModRuleTriggerType.keyword
            or rule.trigger.regex_patterns != [record["pattern"]]
            or rule.trigger.keyword_filter or rule.trigger.allow_list):
        return "unexpected trigger or pattern; check AutoMod"
    if rule.exempt_role_ids or rule.exempt_channel_ids:
        return "rule has exemptions; check AutoMod"
    if (len(rule.actions) != 1 or rule.actions[0].type != discord.AutoModRuleActionType.block_message
            or rule.actions[0].custom_message != WARNING):
        return "missing block action or warning; check AutoMod"
    return None


def failure_reason(exc):
    if isinstance(exc, discord.Forbidden) or getattr(exc, "code", None) == 50013:
        return "grant the bot Manage Server"
    if isinstance(exc, discord.HTTPException):
        if "maximum" in exc.text.lower() and "rule" in exc.text.lower():
            return "free a custom keyword rule slot"
        if exc.status == 429:
            return "Discord rate limit; retry later"
        return f"Discord HTTP {exc.status}, code {exc.code}; check AutoMod settings"
    return "Discord unreachable; retry later"


class AutoModMixin:
    async def enable_rule(self, guild, config, key):
        from .boss_lock import locked
        def fail(reason):
            if config.get("boss_lock") == key:
                config["automod_problem"] = reason
                logger.warning("Boss AutoMod unavailable guild=%s: %s", guild.id, reason)
            return False

        async with self._rule_mutex:
            if not locked(config) or config["boss_lock"] != key:
                return False
            record = config.get("helper_rule")
            if record:
                record.pop("verified", None)
            if not (enabled(guild.id) and enabled(guild.id, "BOSS_AUTOMOD_GUILDS")):
                return fail("disabled by operator")
            if not guild.me or not guild.me.guild_permissions.manage_guild:
                return fail("grant the bot Manage Server")
            pattern = display_pattern(await get_guild_owo_prefix(guild.id))
            if record and (record["key"] != key or record["pattern"] != pattern):
                return fail("previous rule differs; unlock and check AutoMod")
            try:
                rules = await guild.fetch_automod_rules()
                if not locked(config) or config["boss_lock"] != key:
                    return False
                # Recover an interrupted create by the stored random name and creator.
                rule = next((r for r in rules if record and r.name == record["name"]
                             and r.creator_id == self.bot.user.id), None)
                if rule is None:
                    if record and any(r.id == record.get("id") for r in rules):
                        return fail("rule changed; check AutoMod")
                    if sum(r.trigger.type == discord.AutoModRuleTriggerType.keyword for r in rules) >= 6:
                        return fail("free a custom keyword rule slot")
                    record = {"name": f"Boss Helper {key} {token_hex(6)}", "key": key, "pattern": pattern}
                    config["helper_rule"] = record
                    await self.persist_config()
                    if not locked(config) or config["boss_lock"] != key:
                        return False
                    created = await guild.create_automod_rule(
                        name=record["name"], event_type=discord.AutoModRuleEventType.message_send,
                        trigger=discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.keyword,
                                                      regex_patterns=[pattern]),
                        actions=[discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message,
                                                           custom_message=WARNING)],
                        enabled=True, reason="Temporary boss display lock")
                    record["id"] = created.id
                    await self.persist_config()
                    rule = await guild.fetch_automod_rule(created.id)
                issue = rule_issue(rule, record, self.bot.user.id)
                if issue:
                    return fail(issue)
            except API_ERRORS as exc:
                return fail(failure_reason(exc))
            if not locked(config) or config["boss_lock"] != key:
                return False
            record.update(id=rule.id, verified=True)
            config.pop("automod_problem", None)
            await self.persist_config()
            return True

    async def retire_rule(self, guild_id, config):
        from .boss_lock import locked
        if not config.get("helper_rule"):
            return True
        async with self._rule_mutex:
            record = config.get("helper_rule")
            if not record:
                return True
            # A create/recovery can finish while maintenance waits for the mutex.
            if (locked(config) and record.get("verified") and record["key"] == config.get("boss_lock")
                    and enabled(guild_id) and enabled(guild_id, "BOSS_AUTOMOD_GUILDS")):
                return False
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return False
            try:
                rules = await guild.fetch_automod_rules()
                for rule in rules:
                    if rule.creator_id != self.bot.user.id:
                        continue
                    if rule.name != record["name"]:
                        if rule.id == record.get("id"):
                            return False
                        continue
                    if record.get("id", rule.id) != rule.id or rule.trigger.regex_patterns != [record["pattern"]]:
                        logger.warning("Changed boss rule needs manual review in guild %s", guild_id)
                        return False
                    try:
                        await rule.delete(reason="Boss lock ended")
                    except discord.NotFound:
                        pass
                    if any(r.id == rule.id for r in await guild.fetch_automod_rules()):
                        return False
            except API_ERRORS:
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
                                 or not rule.get("verified")):
                        now = asyncio.get_running_loop().time()
                        if now >= retry_after.get(guild_id, 0):
                            if await self.retire_rule(guild_id, config):
                                retry_after.pop(guild_id, None)
                            else:
                                retry_after[guild_id] = now + 60
                except Exception:
                    logger.exception("Boss lock maintenance failed in guild %s", gid)
            await asyncio.sleep(5)
