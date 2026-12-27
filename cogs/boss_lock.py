"""Opt-in, occurrence-scoped moderation for verified OwO display cards."""
import asyncio
import time
import logging
from datetime import datetime, timezone

import discord

from .message_utils import safe_reply
from .boss_automod import AutoModMixin, enabled
from .owo_prefix import get_guild_owo_prefix

logger = logging.getLogger(__name__)
CARD_LIMIT = 256


def active_key(config):
    expiry = int(config.get("active_boss_expires_at") or 0)
    if (expiry > time.time() and config.get("last_result") == "active"
            and config.get("active_boss_message_id") and not config.get("active_boss_unverified")):
        return expiry
    return 0


def locked(config):
    key = active_key(config)
    return bool(key and key == config.get("boss_lock") == config.get("generated_boss_bound_expiry")
                == config.get("blueprint_verified_expiry") and config.get("generated_boss_command"))


def clear_lock(config):
    for field in ("boss_lock", "lock_notices"):
        config.pop(field, None)


def new_occurrence(config):
    clear_lock(config)
    config.pop("moderated_expiry", None)
    config.pop("reconciled_expiry", None)
    config.pop("removed_cards", None)
    config.pop("boss_cards", None)
    config.pop("inventory_replies", None)
    config.pop("blueprint_verified_expiry", None)


def status_key(data):
    from . import boss_generator as bg
    if str((data.get("author") or {}).get("id")) != str(bg.OWO_BOT_ID):
        return 0
    text = bg.extract_all_text_from_raw(data).casefold()
    if any(word in text for word in ("mailbox", "you defeated", "battle result", "you dealt")):
        return 0
    if not bg.is_guild_boss_status(data) or not bg.is_explicit_active_boss_status(data):
        return 0
    times = set(bg.extract_discord_timestamps(data))
    return times.pop() if len(times) == 1 and not bg.detect_boss_outcome(text) else 0


def inventory_title(data):
    from . import boss_generator as bg
    if str((data.get("author") or {}).get("id")) != str(bg.OWO_BOT_ID):
        return None
    title, _ = bg.extract_boss_from_raw(data)
    page = bg.extract_boss_page_number(data)
    text = bg.extract_all_text_from_raw(data).casefold()
    if not title or not page or not bg.extract_media_urls(data):
        return None
    if "wear:" not in text or not ("quality:" in text or "###" in text):
        return None
    if any(token in text for token in ("mailbox", "battle result", "you dealt", "your team",
                                        "you defeated", "top 10 damage", "boss ticket", "current streak")):
        return None
    return page, title.casefold()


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


def notice(config):
    from .boss_generator import format_blueprint
    key = config["boss_lock"]
    blueprint = format_blueprint(config["generated_boss_command"], config.get("generated_boss_max_hp"),
                                 config.get("generated_boss_unknown"))
    return ("🔒 This boss has been locked!\nThis boss is too difficult, so please save your tickets.\n"
            f"The boss expires <t:{key}:R> (<t:{key}:t>).\n\nNeon Blueprint\n{blueprint}")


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
            if (key != config.get("generated_boss_bound_expiry") or key != config.get("blueprint_verified_expiry")
                    or not self.has_recent_generated_boss_command(guild.id)):
                return await reply("Generate a Neon blueprint for this boss first: open all three `owo boss i` pages.")
            # Confirm the current occurrence before enabling destructive actions.
            from .boss_generator import fetch_raw_message, format_blueprint, HP_RETRY
            if format_blueprint(config["generated_boss_command"], config.get("generated_boss_max_hp"),
                                config.get("generated_boss_unknown")) == HP_RETRY:
                return await reply(HP_RETRY)
            cid, mid = config["active_boss_channel_id"], config["active_boss_message_id"]
            current = await fetch_raw_message(self.bot, cid, mid)
            if not current or status_key(current) != key or active_key(config) != key:
                return await reply("Could not verify this boss. Show a fresh OwO status and try again.")
            remember(config, cid, mid, key, "status")
            if (config.get("blueprint_verified_expiry") != key or config.get("generated_boss_bound_expiry") != key
                    or int(current.get("id") or 0) != mid or int(current.get("channel_id") or 0) != cid
                    or int(current.get("guild_id") or guild.id) != guild.id):
                return await reply("The blueprint changed. Generate it again for this active boss.")
            config["boss_lock"] = key
            config["moderated_expiry"] = key
            try:
                await self.persist_config()
            except Exception:
                clear_lock(config)
                config.pop("moderated_expiry", None)
                raise
        self.start_guild_boss_watcher(guild.id)
        blocked = await self.enable_rule(guild, config, key)
        if active_key(config) == key and config.get("decision_message_id"):
            await self.clear_boss_decision_message(guild.id)
        count = await self.sweep_cards(guild.id, key)
        count += await self.reconcile_cards(guild, config, key)
        if locked(config) and config.get("boss_lock") == key:
            if str(message.channel.id) not in config.get("lock_notices", {}):
                await self.send_lock_notice(message.channel, config)
                await self.persist_config()
            mode = "AutoMod enabled." if blocked else "AutoMod not confirmed; display cleanup only."
            await reply(f"Locked until <t:{key}:R>. Removed {count} verified card(s). {mode} "
                        "Limited coverage: inaccessible, older or unverified cards may remain.")

    async def reconcile_cards(self, guild, config, key):
        """One bounded pass, only on activation/recovery. Never search ordinary chat for triggers."""
        from .boss_generator import message_to_raw_data, is_boss_trigger
        if (not enabled(guild.id) or not locked(config) or config.get("boss_lock") != key
                or config.get("reconciled_expiry") == key):
            return 0
        config["reconciled_expiry"] = key
        await self.persist_config()
        channels = list(getattr(guild, "text_channels", ())) + list(getattr(guild, "threads", ()))
        if not channels:
            return 0
        prefix = await get_guild_owo_prefix(guild.id)
        cutoff = datetime.fromtimestamp(max(key - 3600, time.time() - 3600), timezone.utc)
        removed = inspected = candidates = 0
        for channel in channels:
            if inspected >= 32 or candidates >= 64 or not locked(config) or config["boss_lock"] != key:
                break
            if channel.guild.id != guild.id or not guild.me:
                continue
            perms = channel.permissions_for(guild.me)
            send = perms.send_messages_in_threads if isinstance(channel, discord.Thread) else perms.send_messages
            if not (perms.view_channel and perms.read_message_history and perms.manage_messages and send):
                continue
            inspected += 1
            try:
                recent = [m async for m in channel.history(limit=25, after=cutoff, oldest_first=False)]
            except discord.HTTPException:
                continue
            anchored = requested = False
            for message in reversed(recent):
                if not locked(config) or config["boss_lock"] != key or candidates >= 64:
                    return removed
                if not message.author.bot:
                    if anchored and is_boss_trigger(message.content, prefix):
                        requested = message.created_at
                    continue
                data = message_to_raw_data(message)
                expiry = status_key(data)
                if expiry:
                    anchored, requested = expiry == key, False
                    if not anchored:
                        continue
                    kind = "status"
                elif anchored and requested and 0 <= (message.created_at - requested).total_seconds() <= 15:
                    found = inventory_title(data)
                    if not found or config.get("blueprint_titles", {}).get(str(found[0])) != found[1]:
                        continue
                    requested = False
                    kind = "inventory"
                else:
                    continue
                if remember(config, channel.id, message.id, key, kind):
                    candidates += 1
                    removed += await self.remove_display(guild.id, channel.id, message.id)
        await self.persist_config()
        return removed

    async def retire_notices(self, guild_id, notices):
        for cid, row in list(notices.items())[:CARD_LIMIT]:
            channel = self.bot.get_channel(int(cid))
            if channel and channel.guild.id == guild_id:
                try:
                    await channel.get_partial_message(row["id"]).delete()
                except discord.HTTPException:
                    pass

    async def sweep_cards(self, guild_id, key):
        config = self.cooldown_config[str(guild_id)]
        removed = 0
        for mid, (cid, expiry, _) in list(config.get("boss_cards", {}).items())[-CARD_LIMIT:]:
            if expiry == key and locked(config) and config["boss_lock"] == key:
                removed += await self.remove_display(guild_id, cid, int(mid))
        return removed

    async def remove_display(self, guild_id, cid, mid, data=None):
        from .boss_generator import fetch_raw_message
        config = self.cooldown_config.get(str(guild_id), {})
        if not enabled(guild_id) or not locked(config):
            return False
        key = config["boss_lock"]
        channel = self.bot.get_channel(cid)
        if not channel or channel.guild.id != guild_id or not channel.guild.me:
            return False
        perms = channel.permissions_for(channel.guild.me)
        send = perms.send_messages_in_threads if isinstance(channel, discord.Thread) else perms.send_messages
        if not (perms.view_channel and perms.manage_messages and send and perms.read_message_history):
            return False
        async with self._card_locks[cid % len(self._card_locks)]:
            async with self._moderation_slots:
                card = config.get("boss_cards", {}).get(str(mid))
                if not card or card[:2] != [cid, key] or not locked(config):
                    return False
                # Gateway and history are hints, not authorization to delete a mutable card.
                if data is not None and card[2] == "status" and status_key(data) != key:
                    return False
                data = await fetch_raw_message(self.bot, cid, mid)
                if not data or int(data.get("id") or 0) != mid or int(data.get("channel_id") or 0) != cid:
                    return False
                if (int(data.get("guild_id") or guild_id) != guild_id or not locked(config)
                        or config["boss_lock"] != key):
                    return False
                if card[2] == "status":
                    if status_key(data) != key:
                        from .boss_generator import is_guild_boss_status, OWO_BOT_ID
                        if (str((data.get("author") or {}).get("id")) == str(OWO_BOT_ID)
                                and is_guild_boss_status(data)):
                            await self.maybe_handle_outcome(guild_id, mid, data)
                        return False
                    tracker = self.bot.get_cog("TicketTracker")
                    if tracker:
                        tracker.queue_boss_snapshot_data(guild_id, cid, mid, data)
                else:
                    found = inventory_title(data)
                    if not found or config.get("blueprint_titles", {}).get(str(found[0])) != found[1]:
                        return False
                if (not enabled(guild_id) or not locked(config) or config["boss_lock"] != key
                        or config.get("boss_cards", {}).get(str(mid)) != card
                        or not channel.permissions_for(channel.guild.me).manage_messages):
                    return False
                try:
                    await channel.get_partial_message(mid).delete()
                except discord.HTTPException:
                    return False
                if not locked(config) or config["boss_lock"] != key:
                    return True
                config["boss_cards"].pop(str(mid), None)
                config["removed_cards"] = (config.get("removed_cards", []) + [mid])[-CARD_LIMIT:]
                entry = config.get("generated_boss_replies", {}).pop(str(mid), {})
                entry["inventory_reply_id"] = config.get("inventory_replies", {}).pop(str(mid), None)
                for field in ("reply_id", "sticky_mirror_id", "inventory_reply_id"):
                    if entry.get(field):
                        try:
                            await channel.get_partial_message(entry[field]).delete()
                        except discord.HTTPException:
                            logger.warning("Could not clean up a helper reply after boss lock")
                if locked(config) and config["boss_lock"] == key:
                    await self.send_lock_notice(channel, config)
                await self.persist_config()
                return True

    async def send_lock_notice(self, channel, config):
        notices = config.setdefault("lock_notices", {})
        previous = notices.get(str(channel.id))
        content = notice(config)
        if previous and previous["content"] == content and time.time() - previous["at"] < 30:
            return
        try:
            if previous and time.time() - previous["at"] < 30:
                await channel.get_partial_message(previous["id"]).edit(
                    content=content, allowed_mentions=discord.AllowedMentions.none())
                previous["content"] = content
                return
            sent = await channel.send(content, allowed_mentions=discord.AllowedMentions.none())
            if config.get("lock_notices") is not notices:
                await sent.delete()
                return
            if previous:
                try:
                    await channel.get_partial_message(previous["id"]).delete()
                except discord.HTTPException:
                    pass
            notices[str(channel.id)] = {"id": sent.id, "at": time.time(), "content": content}
            if len(notices) > CARD_LIMIT:
                del notices[next(iter(notices))]
        except discord.HTTPException:
            logger.warning("Cannot post the boss lock notice in this channel")
