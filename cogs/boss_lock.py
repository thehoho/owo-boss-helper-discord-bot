"""Opt-in, occurrence-scoped moderation for verified OwO display cards."""
import asyncio
import logging
import time
from datetime import datetime, timezone

import discord

from .message_utils import safe_reply
from .boss_automod import API_ERRORS, AutoModMixin, enabled

logger = logging.getLogger(__name__)
CARD_LIMIT = 256
NOTICE_COOLDOWN = 120
NOTICE_DEPTH = 12


def active_key(config):
    expiry = int(config.get("active_boss_expires_at") or 0)
    if (expiry > time.time() and config.get("last_result") == "active"
            and config.get("active_boss_message_id") and not config.get("active_boss_unverified")):
        return expiry
    return 0


def locked(config):
    key = active_key(config)
    return bool(key and key == config.get("boss_lock"))


def current_inventory(config):
    key = active_key(config)
    return bool(key and key == config.get("generated_boss_bound_expiry") == config.get("blueprint_verified_expiry"))


def clear_lock(config):
    for cid, row in config.get("lock_notices", {}).items():
        config.setdefault("retired_lock_notices", {})[str(row["id"])] = int(cid)
    for field in ("boss_lock", "lock_notices", "automod_problem", "reconciled_expiry", "lock_cleanup"):
        config.pop(field, None)


def new_occurrence(config):
    clear_lock(config)
    config.pop("moderated_expiry", None)
    config.pop("removed_cards", None)
    config.pop("boss_cards", None)
    config.pop("inventory_replies", None)
    config.pop("blueprint_verified_expiry", None)


def status_key(data):
    """Verify the resulting OwO card, never infer deletability from the command that preceded it."""
    from . import boss_generator as bg
    if str((data.get("author") or {}).get("id")) != str(bg.OWO_BOT_ID):
        return 0
    text = bg.extract_all_text_from_raw(data).casefold()
    if any(word in text for word in ("mailbox", "you defeated", "battle result", "you dealt",
                                     "boss ticket", "your team", "wear:", "quality:")):
        return 0
    if not bg.is_guild_boss_status(data) or not bg.is_explicit_active_boss_status(data):
        return 0
    times = set(bg.extract_discord_timestamps(data))
    return times.pop() if len(times) == 1 and not bg.detect_boss_outcome(text) else 0


def remember(config, channel, message, key, kind):
    if not key or key != active_key(config) or message in config.get("removed_cards", []):
        return False
    cards = config.setdefault("boss_cards", {})
    row = [channel, key, kind]
    if cards.get(str(message)) == row:
        return False
    cards[str(message)] = row
    if len(cards) > CARD_LIMIT:
        oldest = min(cards, key=int)
        del cards[oldest]
        config.get("inventory_replies", {}).pop(oldest, None)
    return True


def notice(config, *, removed, recent, sticky=False):
    from .boss_generator import format_blueprint, HP_RETRY
    key = config["boss_lock"]
    rule = config.get("helper_rule") or {}
    mode = "enabled" if rule.get("verified") and rule.get("id") and rule.get("key") == key else "unavailable"
    if mode != "enabled" and config.get("automod_problem"):
        mode += ": " + config["automod_problem"]
    cards = "Boss cards removed." if removed else "No boss cards removed."
    line = (f"🔒 Boss locked · unlocks <t:{key}:R>. Save your tickets. AutoMod {mode}."
            if sticky else f"🔒 Locked until <t:{key}:t>. {cards} AutoMod {mode}.")
    if recent and current_inventory(config):
        blueprint = format_blueprint(config.get("generated_boss_command"), config.get("generated_boss_max_hp"),
                                     config.get("generated_boss_unknown"))
        if blueprint != HP_RETRY and len(line) + 1 + len(blueprint) <= 2000:
            return f"{line}\n{blueprint}"
    return line + ("\nUse `owo boss i` and open all three pages to generate the blueprint." if sticky else "")


class BossLockMixin(AutoModMixin):
    def can_lock(self, member, guild_id):
        roles = self.decision_role_ids(guild_id)
        return bool(getattr(getattr(member, "guild_permissions", None), "administrator", False)
                    or any(role.id in roles for role in getattr(member, "roles", ())))

    async def lock_command(self, message, unlock):
        guild = message.guild

        async def reply(content):
            await safe_reply(message, content, mention_author=False, allowed_mentions=discord.AllowedMentions.none())

        if not self.can_lock(message.author, guild.id):
            return await reply("Only administrators or configured boss decision roles can lock or unlock.")
        config = self.cooldown_config.setdefault(str(guild.id), {})
        async with self.get_boss_hp_refresh_lock(guild.id):
            if unlock:
                if not config.get("boss_lock") and not config.get("helper_rule"):
                    return await reply("No boss is locked.")
                notices = config.get("lock_notices", {})
                clear_lock(config)
                await self.persist_config()
                removed = await self.retire_rule(guild.id, config)
                await self.retire_notices(guild.id, notices)
                if not removed:
                    return await reply("Card deletion stopped. AutoMod cleanup pending; check the server rule.")
                return await reply("🔓 Boss unlocked. New OwO cards will stay visible.")
            if not enabled(guild.id):
                return await reply("Boss moderation is not enabled for this server.")
            if locked(config):
                return await reply("This boss is already locked.")
            key = active_key(config)
            if not key:
                return await reply("No verified active boss. Show an active OwO boss status first.")
            # Confirm the current occurrence before enabling destructive actions.
            from .boss_generator import fetch_raw_message
            cid, mid = config["active_boss_channel_id"], config["active_boss_message_id"]
            current = await fetch_raw_message(self.bot, cid, mid)
            if (not current or status_key(current) != key or active_key(config) != key
                    or int(current.get("id") or 0) != mid or int(current.get("channel_id") or 0) != cid
                    or int(current.get("guild_id") or guild.id) != guild.id):
                return await reply("Could not verify this boss. Show a fresh OwO status and try again.")
            remember(config, cid, mid, key, "status")
            config["boss_lock"] = key
            config["moderated_expiry"] = key
            try:
                await self.persist_config()
            except Exception:
                clear_lock(config)
                config.pop("moderated_expiry", None)
                raise
        self.start_guild_boss_watcher(guild.id)
        await self.enable_rule(guild, config, key)
        if locked(config) and config.get("boss_lock") == key and config.get("decision_message_id"):
            await self.clear_boss_decision_message(guild.id)
        if locked(config) and config.get("boss_lock") == key:
            if config.get("channel_id") and not await self.refresh_lock_sticky(guild.id, config):
                await reply("Boss locked. Check my View Channel, Read Message History and Send Messages permissions in the boss channel.")
        await self.reconcile_cards(guild, config, key, message.channel)

    def queue_reconciliation(self, guild, config, key):
        self._rule_check[guild.id] = asyncio.get_running_loop().time() + 120
        record = config.get("helper_rule")
        if record:
            record.pop("verified", None)  # A previous process's readback is not evidence.

        async def recover():
            try:
                # Rule grammar can change between releases. Only replace our
                # exact saved rule, preserving the encounter and sticky.
                if record:
                    from .boss_automod import display_pattern, get_guild_owo_prefix
                    if record["pattern"] != display_pattern(await get_guild_owo_prefix(guild.id)):
                        record["replace"] = True
                        await self.retire_rule(guild.id, config)
                await self.enable_rule(guild, config, key)
                await self.refresh_lock_sticky(guild.id, config, verify=True)
                for cid in list(config.get("lock_notices", {})):
                    if int(cid) == config.get("channel_id"):
                        continue
                    if not locked(config) or config["boss_lock"] != key:
                        return
                    channel = self.bot.get_channel(int(cid))
                    if channel and channel.guild.id == guild.id:
                        await self.send_lock_notice(channel, config, verify=True)
                await self.reconcile_cards(guild, config, key)
            except Exception:
                logger.exception("Boss lock recovery failed guild=%s", guild.id)
        task = asyncio.create_task(recover())
        self._recovery_tasks.add(task)
        task.add_done_callback(self._recovery_tasks.discard)

    async def reconcile_cards(self, guild, config, key, command_channel=None):
        """Fast path first, then page only the active encounter, including active threads."""
        from .boss_generator import is_guild_boss_status, message_to_raw_data, OWO_BOT_ID

        report = {"expiry": key, "removed": 0, "inaccessible": [], "failed_channels": [],
                  "failed": 0, "unverified": 0, "scanned": 0, "complete": False}

        def current():
            return (enabled(guild.id) and locked(config) and config.get("boss_lock") == key
                    and config.get("lock_cleanup") is report)

        if not enabled(guild.id) or not locked(config) or config.get("boss_lock") != key:
            return 0
        config["lock_cleanup"] = report
        await self.sweep_cards(guild.id, key, report)
        if not current():
            return report["removed"]
        channels = {ch.id: ch for ch in (*getattr(guild, "text_channels", ()), *getattr(guild, "threads", ()))}
        if hasattr(guild, "active_threads"):
            try:
                channels.update((ch.id, ch) for ch in await guild.active_threads())
            except (discord.HTTPException, OSError, asyncio.TimeoutError):
                report["thread_listing_failed"] = True
        # OwO's one-hour escape timer is absolute. First seen can be much later than spawn.
        start = datetime.fromtimestamp(key - 3600, timezone.utc)
        end = discord.utils.utcnow()
        pending = iter(channels.values())

        async def scan(channel):
            if channel.guild.id != guild.id or not guild.me:
                report["inaccessible"].append(channel.id)
                return
            perms = channel.permissions_for(guild.me)
            if not (perms.view_channel and perms.read_message_history and perms.manage_messages):
                report["inaccessible"].append(channel.id)
                return
            # discord.py paginates after the lower bound (100/page), respecting route limits.
            async for message in channel.history(limit=None, after=start, before=end, oldest_first=True):
                if not current():
                    return
                if message.author.id != OWO_BOT_ID:
                    continue
                data = message_to_raw_data(message)
                candidate = status_key(data)
                if candidate != key:
                    if not candidate and is_guild_boss_status(data):
                        report["unverified"] += 1
                    continue
                await self.remove_display(guild.id, channel.id, message.id, data,
                                          history_channel=channel, report=report)
            report["scanned"] += 1

        async def worker():
            for channel in pending:
                async with self._history_slots:
                    if not current():
                        return
                    try:
                        await scan(channel)
                    except discord.Forbidden:
                        report["inaccessible"].append(channel.id)
                    except (discord.HTTPException, OSError, asyncio.TimeoutError):
                        report["failed_channels"].append(channel.id)

        await asyncio.gather(*(worker() for _ in range(min(3, len(channels)))))
        if current():
            report["complete"] = True
            if command_channel and str(command_channel.id) not in config.get("lock_notices", {}):
                await self.send_lock_notice(command_channel, config, removed=bool(report["removed"]))
            logger.info("Boss cleanup guild=%s result=%s", guild.id, report)
            await self.persist_config()
        return report["removed"]

    async def retire_notices(self, guild_id, notices):
        config = self.cooldown_config.get(str(guild_id), {})
        if not notices and not config.get("retired_lock_notices"):
            return
        pending = config.setdefault("retired_lock_notices", {})
        pending.update({str(row["id"]): int(cid) for cid, row in notices.items()})
        async with self._notice_mutex[guild_id % len(self._notice_mutex)]:
            for mid, cid in list(pending.items()):
                channel = self.bot.get_channel(cid)
                if not channel or channel.guild.id != guild_id:
                    continue
                try:
                    saved = await channel.fetch_message(int(mid))
                    if (saved.author.id == self.bot.user.id and not saved.pinned
                            and saved.content.startswith("🔒 ")):
                        await saved.delete()
                except discord.NotFound as exc:
                    if exc.code not in (10003, 10008):
                        continue
                except API_ERRORS:
                    logger.warning("Lock notice cleanup pending guild=%s", guild_id)
                    continue
                pending.pop(mid, None)
            if not pending:
                config.pop("retired_lock_notices", None)
            await self.persist_config()

    async def sweep_cards(self, guild_id, key, report=None):
        config = self.cooldown_config[str(guild_id)]
        removed = 0
        for mid, (cid, expiry, kind) in list(config.get("boss_cards", {}).items()):
            if kind == "status" and expiry == key and locked(config) and config["boss_lock"] == key:
                removed += await self.remove_display(guild_id, cid, int(mid), report=report)
        return removed

    async def remove_display(self, guild_id, cid, mid, data=None, *, history_channel=None, report=None):
        from .boss_generator import fetch_raw_message
        config = self.cooldown_config.get(str(guild_id), {})
        if not enabled(guild_id) or not locked(config):
            return False
        key = config["boss_lock"]
        channel = history_channel or self.bot.get_channel(cid)

        def failed(reason="failed"):
            if report is not None:
                report[reason] += 1
            return False

        def current():
            return (enabled(guild_id) and locked(config) and config["boss_lock"] == key
                    and (report is None or config.get("lock_cleanup") is report))

        if not channel or channel.id != cid or channel.guild.id != guild_id or not channel.guild.me:
            return failed()
        perms = channel.permissions_for(channel.guild.me)
        if not (perms.view_channel and perms.manage_messages and perms.read_message_history):
            return failed()
        async with self._card_locks[cid % len(self._card_locks)]:
            async with self._moderation_slots:
                if not current() or mid in config.get("removed_cards", []):
                    return False
                card = config.get("boss_cards", {}).get(str(mid))
                if history_channel is None and card != [cid, key, "status"]:
                    return False
                if data is not None and status_key(data) != key:
                    return failed("unverified")
                try:
                    data = await fetch_raw_message(self.bot, cid, mid)
                except (OSError, asyncio.TimeoutError):
                    return failed()
                if not data:
                    return failed()
                if not current():
                    return False
                if (int(data.get("id") or 0) != mid or int(data.get("channel_id") or 0) != cid
                        or int(data.get("guild_id") or guild_id) != guild_id):
                    return failed("unverified")
                if data.get("pinned"):
                    return failed("unverified")
                if status_key(data) != key:
                    from .boss_generator import is_guild_boss_status, OWO_BOT_ID
                    if (str((data.get("author") or {}).get("id")) == str(OWO_BOT_ID)
                            and is_guild_boss_status(data)):
                        await self.maybe_handle_outcome(guild_id, mid, data)
                    return failed("unverified")
                tracker = self.bot.get_cog("TicketTracker")
                if tracker:
                    tracker.queue_boss_snapshot_data(guild_id, cid, mid, data)
                if not current() or not channel.permissions_for(channel.guild.me).manage_messages:
                    return failed()
                try:
                    await channel.get_partial_message(mid).delete()
                    try:
                        await channel.fetch_message(mid)
                    except discord.NotFound as exc:
                        if exc.code != 10008:  # Unknown Message, not an inaccessible channel
                            return failed()
                    else:
                        return failed()
                except (discord.HTTPException, OSError, asyncio.TimeoutError):
                    return failed()
                if report is not None:
                    report["removed"] += 1
                if not current():
                    return True
                config.get("boss_cards", {}).pop(str(mid), None)
                config["removed_cards"] = (config.get("removed_cards", []) + [mid])[-CARD_LIMIT:]
                entry = config.get("generated_boss_replies", {}).pop(str(mid), {})
                for field in ("reply_id", "sticky_mirror_id"):
                    if entry.get(field):
                        try:
                            await channel.get_partial_message(entry[field]).delete()
                        except discord.HTTPException:
                            logger.warning("Could not clean up a helper reply after boss lock")
                if locked(config) and config["boss_lock"] == key:
                    await self.send_lock_notice(channel, config, removed=True)
                await self.persist_config()
                return True

    async def refresh_lock_sticky(self, guild_id, config, *, verify=False):
        cid = int(config.get("channel_id") or 0)
        if not cid or not locked(config):
            return False
        channel = self.bot.get_channel(cid)
        if not channel or channel.guild.id != guild_id:
            return False
        return await self.send_lock_notice(channel, config, verify=verify)

    async def send_lock_notice(self, channel, config, *, removed=None, verify=False):
        gid, cid = channel.guild.id, str(channel.id)
        key = config.get("boss_lock")
        if not key or self.cooldown_config.get(str(gid)) is not config:
            return False
        async with self._notice_mutex[gid % len(self._notice_mutex)]:
            if not locked(config) or config["boss_lock"] != key:
                return False
            now = time.time()
            if now < self._notice_retry.get(channel.id, 0):
                return False
            self._notice_retry.pop(channel.id, None)
            notices = config.setdefault("lock_notices", {})
            previous = notices.get(cid)
            sticky = channel.id == int(config.get("channel_id") or 0)
            if sticky and channel.id in config.get("retired_lock_notices", {}).values():
                return False
            removed = bool(removed or (previous or {}).get("removed"))
            content = notice(config, removed=removed, recent=self.has_recent_generated_boss_command(gid),
                             sticky=sticky)
            mentions = discord.AllowedMentions.none()

            def current():
                return locked(config) and config.get("lock_notices") is notices and config["boss_lock"] == key

            try:
                if previous:
                    move = (sticky and previous.get("chat", 0) >= NOTICE_DEPTH
                            and now - previous["at"] >= NOTICE_COOLDOWN)
                    probe = verify or move or (sticky and now - previous.get("checked", previous["at"]) >= NOTICE_COOLDOWN)
                    try:
                        if probe:
                            live = await channel.fetch_message(previous["id"])
                            if not current() or live.author.id != self.bot.user.id:
                                return False
                            previous["checked"] = now
                            previous["content"] = live.content
                            if live.pinned:
                                previous["chat"] = 0
                            if move and not live.pinned:
                                await live.delete()
                                notices.pop(cid, None)
                        if cid in notices:
                            if previous["content"] != content:
                                await channel.get_partial_message(previous["id"]).edit(
                                    content=content, allowed_mentions=mentions)
                                previous.update(content=content, removed=removed)
                                await self.persist_config()
                            return True
                    except discord.NotFound as exc:
                        if exc.code != 10008:
                            raise
                        if now < previous.get("recovered", 0) + 60:
                            self._notice_retry[channel.id] = previous["recovered"] + 60
                            return False
                        notices.pop(cid, None)
                if not current():
                    return False
                sent = await channel.send(content, allowed_mentions=mentions)
                if not current():
                    await sent.delete()
                    return False
                notices[cid] = {"id": sent.id, "at": now, "content": content, "removed": removed}
                if previous:
                    notices[cid]["recovered"] = now
                await self.persist_config()
                return True
            except API_ERRORS:
                self._notice_retry[channel.id] = now + 60
                logger.warning("Cannot maintain boss lock notice guild=%s channel=%s", gid, cid)
                return False
