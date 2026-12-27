import asyncio
import copy
import re
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from cogs import boss_generator as bg
from cogs.boss_lock import locked, remember, status_key, new_occurrence
from cogs.boss_automod import display_pattern, enabled


class GuildSandbox(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", BOSS_LOCK_GUILDS="1", BOSS_AUTOMOD_GUILDS=""))
        self.expiry = int(time.time()) + 500
        self.guild = NS(id=1, me=object())
        self.mod = NS(id=88, bot=False, roles=[NS(id=444)], guild_permissions=NS(administrator=False, manage_guild=True))
        self.messages = {}
        self.channels = {}
        for cid in (10, 20, 30):
            perms = NS(view_channel=True, read_message_history=True, manage_messages=cid != 30, send_messages=True)
            channel = NS(id=cid, guild=self.guild, permissions_for=Mock(return_value=perms),
                         send=AsyncMock(return_value=NS(id=cid+1000)))
            channel.get_partial_message = lambda mid: self.messages.setdefault(mid, NS(delete=AsyncMock(), edit=AsyncMock()))
            self.channels[cid] = channel
        self.msg = NS(guild=self.guild, channel=self.channels[10], author=self.mod, id=110, content="! boss lock")
        self.tracker = Mock()
        self.cog = bg.BossGenerator(NS(get_channel=self.channels.get, get_cog=lambda _: self.tracker))
        self.config = dict(active_boss_expires_at=self.expiry, active_boss_channel_id=10, active_boss_message_id=100,
                           active_boss_message_ids=[100], last_result="active", decision_role_ids=[444],
                           generated_boss_bound_expiry=self.expiry, blueprint_verified_expiry=self.expiry,
                           generated_boss_created_at=int(time.time()), generated_boss_command="neon b myself vs a, b, c -hp 1 2 3 -m",
                           generated_boss_max_hp=[12345, 23456, 34567], blueprint_titles={"1": "lvl 30 epic pig"})
        self.cog.cooldown_config = {"1": self.config}
        self.cog.persist_config = AsyncMock()
        self.cog.clear_boss_decision_message = AsyncMock()
        self.cog.start_guild_boss_watcher = Mock()
        self.cog.should_refresh_boss_sticky_on_message = Mock(return_value=False)
        self.reply = self.enterContext(patch("cogs.boss_lock.safe_reply", new_callable=AsyncMock))
        self.fetch = self.enterContext(patch.object(bg, "fetch_raw_message", side_effect=self.card))
        self.enterContext(patch.object(bg, "get_guild_helper_prefix", return_value="!"))

    def card(self, bot=None, cid=10, mid=100):
        return {"author": {"id": str(bg.OWO_BOT_ID)}, "channel_id": str(cid), "id": str(mid), "guild_id": "1",
                "content": f"A Guild Boss Appeared! Top 10 Damage Dealt runs away <t:{self.expiry}:R> 4 fighters 5 defeated"}

    async def test_custom_prefix_and_staff_only(self):
        self.msg.content = "h boss lock"
        await self.cog.on_message(self.msg)
        self.reply.assert_not_called()
        self.msg.content = "!bosslock"
        self.mod.roles = [NS(id=445, name="Boss decision")]
        await self.cog.on_message(self.msg)
        self.assertIn("administrators", self.reply.await_args.args[1])
        self.fetch.assert_not_called()
        self.mod.guild_permissions.administrator = True
        await self.cog.on_message(self.msg)
        self.assertTrue(locked(self.config))
        self.mod.guild_permissions.administrator = False
        self.msg.content = "! boss unlock"
        await self.cog.on_message(self.msg)
        self.assertTrue(locked(self.config))
        self.mod.roles = [NS(id=444)]
        await self.cog.on_message(self.msg)
        self.assertFalse(locked(self.config))
        await self.cog.on_message(self.msg)
        self.assertIn("No boss", self.reply.await_args.args[1])

    async def test_moderation_disabled_by_default(self):
        with patch.dict("os.environ", BOSS_LOCK_GUILDS=""):
            await self.cog.on_message(self.msg)
            self.assertIn("not enabled", self.reply.await_args.args[1])
            self.config["boss_lock"] = self.expiry
            remember(self.config, 10, 100, self.expiry, "status")
            self.assertEqual(await self.cog.sweep_cards(1, self.expiry), 0)
            self.fetch.assert_not_called()

    async def test_global_rollout_single_notice_and_unlock(self):
        self.guild.me = NS(guild_permissions=NS(manage_guild=True))
        self.guild.create_automod_rule = AsyncMock(return_value=NS(id=47))
        self.cog.bot.user = NS(id=99)
        self.cog.bot.get_guild = lambda _: self.guild
        with patch.dict("os.environ", BOSS_LOCK_GUILDS="*", BOSS_AUTOMOD_GUILDS="*"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="w"):
            self.assertTrue(enabled(23456))
            self.assertTrue(enabled(23456, "BOSS_AUTOMOD_GUILDS"))
            await self.cog.on_message(self.msg)
            self.channels[10].send.assert_awaited_once()
            self.assertEqual(self.channels[10].send.await_args.args[0],
                             f"🔒 Locked until <t:{self.expiry}:t>. Boss cards removed. AutoMod enabled.\n"
                             "`neon b myself vs a, b, c -hp 1/12345 2/23456 3/34567 -m`")
            self.reply.assert_not_called()
            args = self.guild.create_automod_rule.await_args.kwargs
            rule = NS(id=47, creator_id=99, name=args["name"], trigger=args["trigger"], delete=AsyncMock())
            self.guild.fetch_automod_rules = AsyncMock(return_value=[rule])
            await self.cog.lock_command(self.msg, True)
            rule.delete.assert_awaited_once()
            self.messages[1010].delete.assert_awaited_once()
            self.assertFalse(locked(self.config))
        with patch.dict("os.environ", BOSS_LOCK_GUILDS="1, *, 2"):
            self.assertTrue(enabled(2))
            self.assertFalse(enabled(3))

    async def test_automod_exact_commands_and_ownership(self):
        for prefix in ("w", "g", "o", "?", "$", ".", "!!"):
            rule = re.compile(display_pattern(prefix))
            for ok in ("OwObOss", "owo boss i", prefix+"boss", prefix+"  BOSS I", prefix+"bossi"):
                self.assertTrue(rule.fullmatch(ok))
            for bad in ("boss", "owo boss fight", "owo boss t", "please owo boss", "xboss", "h boss lock"):
                self.assertFalse(rule.fullmatch(bad))
        self.guild.me = NS(guild_permissions=NS(manage_guild=True))
        self.guild.create_automod_rule = AsyncMock(return_value=NS(id=47))
        self.config["boss_lock"] = self.expiry
        self.cog.bot.user = NS(id=99)
        self.cog.bot.get_guild = lambda _: self.guild
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="g"):
            self.assertTrue(await self.cog.enable_rule(self.guild, self.config, self.expiry))
        args = self.guild.create_automod_rule.await_args.kwargs
        own = NS(id=47, creator_id=99, name=args["name"], trigger=args["trigger"], delete=AsyncMock())
        staff = NS(id=48, creator_id=21, name=args["name"], delete=AsyncMock())
        self.guild.fetch_automod_rules = AsyncMock(return_value=[staff, own])
        await self.cog.lock_command(self.msg, True)
        own.delete.assert_awaited_once()
        staff.delete.assert_not_called()
        self.assertNotIn("helper_rule", self.config)

    async def test_bounded_thread_history_once(self):
        self.config["boss_lock"] = self.expiry
        channel = self.channels[20]
        self.guild.threads = [channel, self.channels[30]]
        async def history(**kwargs):
            self.assertEqual(kwargs["limit"], 25)
            yield NS(author=NS(bot=True), id=202)
        channel.history = Mock(side_effect=history)
        with patch.object(bg, "message_to_raw_data", return_value=self.card(cid=20, mid=202)), patch.object(
                bg, "get_guild_owo_prefix", return_value="w"):
            self.assertEqual(await self.cog.reconcile_cards(self.guild, self.config, self.expiry), 1)
            self.assertEqual(await self.cog.reconcile_cards(self.guild, self.config, self.expiry), 0)
        channel.history.assert_called_once()
        self.messages[202].delete.assert_awaited_once()

    async def test_changed_result_and_expiry_during_fetch(self):
        self.config["boss_lock"] = self.expiry
        remember(self.config, 10, 100, self.expiry, "status")
        self.cog.maybe_handle_outcome = AsyncMock()
        self.fetch.side_effect = lambda *args: dict(self.card(), content="Guild Boss Defeated! Top 10 Damage Dealt")
        self.assertFalse(await self.cog.remove_display(1, 10, 100, self.card()))
        self.cog.maybe_handle_outcome.assert_awaited_once()
        def change(*args):
            new_occurrence(self.config)
            return self.card()
        self.fetch.side_effect = change
        self.assertFalse(await self.cog.remove_display(1, 10, 100, self.card()))
        self.assertNotIn(100, self.messages)

    async def test_missing_status_is_not_reported_as_escape(self):
        self.config.update(boss_lock=self.expiry, moderated_expiry=self.expiry, removed_cards=[100])
        self.cog.record_boss_report_outcome = AsyncMock()
        with patch("time.time", return_value=self.expiry + 1):
            await self.cog.finish_boss_escape(1, 100, self.expiry, boss_key=self.expiry)
        self.assertEqual(self.config["last_result"], "unresolved")
        self.cog.record_boss_report_outcome.assert_not_called()
        self.assertFalse(locked(self.config))

    async def test_multiple_channels_recovery_and_no_orphans(self):
        for cid in (20, 30):
            remember(self.config, cid, cid+100, self.expiry, "status")
        self.config["generated_boss_replies"] = {"100": {"reply_id": 500, "sticky_mirror_id": 501}}
        await self.cog.on_message(self.msg)
        self.assertTrue(locked(self.config))
        for mid in (100, 120, 500, 501):
            self.messages[mid].delete.assert_awaited_once()
        self.assertNotIn(130, self.messages)
        self.assertIn("-hp 1/12345 2/23456 3/34567 -m", self.channels[20].send.await_args.args[0])
        self.assertIn(f"<t:{self.expiry}:t>", self.channels[10].send.await_args.args[0])
        self.assertEqual(self.tracker.queue_boss_snapshot_data.call_count, 2)
        self.cog.cooldown_config["1"] = copy.deepcopy(self.config)
        self.assertTrue(locked(self.cog.cooldown_config["1"]))
        await self.cog.sweep_cards(1, self.expiry)
        self.messages[100].delete.assert_awaited_once()
        await self.cog.on_message(self.msg)
        self.assertIn("already", self.reply.await_args.args[1])

    async def test_concurrency_and_cross_guild(self):
        self.config["boss_lock"] = self.expiry
        async def show(mid):
            await self.cog.observe_display(1, 10, mid, self.card(mid=mid))
        await asyncio.gather(show(111), show(111), show(112))
        self.messages[111].delete.assert_awaited_once()
        self.channels[10].send.assert_awaited_once()
        self.channels[10].guild = NS(id=2, me=object())
        await show(113)
        self.assertNotIn(113, self.messages)
        self.assertFalse(await self.cog.remove_display(2, 10, 111, self.card(mid=111)))

    async def test_optional_blueprint_never_shows_old_or_invalid_command(self):
        for change in ({"blueprint_verified_expiry": None}, {"generated_boss_bound_expiry": self.expiry-1},
                       {"generated_boss_created_at": 1}, {"generated_boss_unknown": [2]},
                       {"generated_boss_command": "invalid"}, {"generated_boss_command": None}):
            with self.subTest(change=change):
                self.cog.cooldown_config["1"] = config = dict(self.config, **change)
                await self.cog.lock_command(self.msg, False)
                self.assertTrue(locked(config))
                self.assertEqual(self.channels[10].send.await_args.args[0],
                                 f"🔒 Locked until <t:{self.expiry}:t>. Boss cards removed. AutoMod unavailable.")

    async def test_no_blueprint_no_inventory_deletion_or_false_success(self):
        for k in ("generated_boss_command", "blueprint_verified_expiry", "generated_boss_bound_expiry"):
            self.config.pop(k)
        self.channels[10].permissions_for.return_value.manage_messages = False
        await self.cog.on_message(self.msg)
        self.assertTrue(locked(self.config))
        self.assertEqual(self.channels[10].send.await_args.args[0],
                         f"🔒 Locked until <t:{self.expiry}:t>. No boss cards removed. AutoMod unavailable.")
        await self.cog.send_lock_notice(self.channels[10], self.config)
        self.assertNotIn(1010, self.messages)
        session = bg.BossSession(99, 20)
        session.expiry, session.trigger_id = self.expiry, 200
        data = dict(self.card(cid=20, mid=201), content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn",
                    components=[{"label":"1/3"}], attachments=[{"url":"https://fixture.invalid/pig.png"}])
        self.assertFalse(await self.cog.observe_display(1, 20, 201, data, session))
        self.assertNotIn(201, self.messages)

    async def test_stale_confirm(self):
        self.fetch.side_effect = None
        self.fetch.return_value = None
        await self.cog.on_message(self.msg)
        self.assertFalse(locked(self.config))
        self.config["active_boss_expires_at"] -= 501
        await self.cog.on_message(self.msg)
        self.assertIn("No verified", self.reply.await_args.args[1])

    async def test_inventory_lock_and_non_cards(self):
        self.config["boss_lock"] = self.expiry
        session = bg.BossSession(99, 10)
        session.expiry, session.trigger_id = self.expiry, 200
        data = self.card(mid=201)
        data.update(content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn", components=[{"label":"1/3"}],
                    attachments=[{"url":"https://fixture.invalid/pig.png"}])
        self.config["inventory_replies"] = {"201": 991}
        self.fetch.side_effect = lambda bot, cid, mid: data if mid == 201 else None
        self.assertTrue(await self.cog.observe_display(1, 10, 201, data, session))
        self.messages[201].delete.assert_awaited_once()
        self.messages[991].delete.assert_awaited_once()
        self.assertFalse(self.config["inventory_replies"])
        for content in ("You defeated a guild boss!", "Mailbox", "Battle result", "Your team", "You dealt 12"):
            other = dict(data, content=data["content"] + " " + content, id="202")
            await self.cog.observe_display(1, 10, 202, other, session)
        self.assertNotIn(202, self.messages)
        self.assertFalse(await self.cog.observe_display(1, 10, 199, dict(data, id="199"), session))
        for raw in (dict(self.card(), author={"id": "1"}), dict(self.card(), content="Guild Boss Defeated!"),
                    dict(self.card(), content=self.card()["content"] + " Mailbox")):
            self.assertFalse(status_key(raw))
        old = self.card(mid=203)
        old["content"] = old["content"].replace(str(self.expiry), str(self.expiry-20))
        await self.cog.observe_display(1, 10, 203, old)
        self.assertNotIn(203, self.messages)

    async def test_release_and_stale_outcome(self):
        self.config["boss_lock"] = self.expiry
        self.assertIn("locked", await self.cog.set_boss_decision(1, "hit", 88))
        self.assertIsNone(self.cog.claim_boss_outcome(1, 80, "escaped", int(time.time()), self.expiry-500))
        self.assertTrue(locked(self.config))
        self.cog.claim_boss_outcome(1, 100, "defeated", int(time.time()), self.expiry)
        self.assertFalse(locked(self.config))
        self.assertNotIn("boss_lock", self.config)

    async def test_gateway_delete_then_capture_and_ignore_duplicate(self):
        self.config["boss_lock"] = self.expiry
        self.cog.bot.get_cog = lambda name: self.tracker if name == "TicketTracker" else None
        payload = NS(guild_id=1, channel_id=20, message_id=250, data=self.card(cid=20, mid=250))
        await self.cog.on_raw_message_edit(payload)
        await self.cog.on_raw_message_edit(payload)
        self.tracker.queue_boss_snapshot_data.assert_called()
        self.messages[250].delete.assert_awaited_once()
        self.channels[20].send.assert_awaited_once()
        self.assertEqual(self.config["active_boss_expires_at"], self.expiry)
        self.assertTrue(locked(self.config))
        payload.message_id = 251
        payload.data = self.card(cid=20, mid=251)
        payload.data["content"] = payload.data["content"].replace(str(self.expiry), str(self.expiry+400))
        self.cog.send_new_boss_message = AsyncMock()
        await self.cog.on_raw_message_edit(payload)
        self.assertFalse(locked(self.config))
        self.assertNotIn(251, self.messages)

    async def test_configured_inventory_trigger_and_create(self):
        self.config["boss_lock"] = self.expiry
        self.msg.content = "? boss i"
        with patch.dict(bg.active_sessions, {}), patch.object(bg, "get_guild_owo_prefix", return_value="?"):
            await self.cog.on_message(self.msg)
            self.assertEqual(bg.active_sessions[10].expiry, self.expiry)
            data = self.card(mid=240)
            data.update(content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn", components=[{"label":"1/3"}],
                        attachments=[{"url":"https://fixture.invalid/pig.png"}])
            message = NS(author=NS(id=bg.OWO_BOT_ID, bot=True), guild=self.guild, channel=self.channels[10], id=240)
            self.fetch.side_effect = lambda *args: data
            with patch.object(bg, "message_to_raw_data", return_value=data):
                await self.cog.on_message(message)
            self.messages[240].delete.assert_awaited_once()
            self.assertNotIn(10, bg.active_sessions)

    async def test_failed_delete_is_not_counted(self):
        self.config["boss_lock"] = self.expiry
        remember(self.config, 10, 100, self.expiry, "status")
        msg = self.channels[10].get_partial_message(100)
        msg.delete.side_effect = bg.discord.Forbidden(NS(status=403, reason="Forbidden"), "Denied")
        self.assertEqual(await self.cog.sweep_cards(1, self.expiry), 0)
        self.channels[10].send.assert_not_called()
        self.assertIn("100", self.config["boss_cards"])

    async def test_expiry_and_new_occurrence(self):
        self.config["boss_lock"] = self.expiry
        with patch("cogs.boss_lock.time.time", return_value=self.expiry):
            self.assertFalse(locked(self.config))
            self.assertFalse(await self.cog.remove_display(1, 10, 100, self.card()))
        new_occurrence(self.config)
        self.assertNotIn("blueprint_verified_expiry", self.config)
        self.assertFalse(locked(self.config))
