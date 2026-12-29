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
            channel.fetch_message = AsyncMock(side_effect=bg.discord.NotFound(
                NS(status=404, reason="Not Found"), {"code": 10008, "message": "Unknown Message"}))
            channel.get_partial_message = lambda mid: self.messages.setdefault(mid, NS(delete=AsyncMock(), edit=AsyncMock()))
            self.channels[cid] = channel
        self.msg = NS(guild=self.guild, channel=self.channels[10], author=self.mod, id=110, content="! boss lock")
        self.tracker = Mock()
        self.cog = bg.BossGenerator(NS(get_channel=self.channels.get, get_cog=lambda _: self.tracker, user=NS(id=99)))
        def lookup(mid):
            if mid < 1000:
                raise bg.discord.NotFound(NS(status=404, reason="Not Found"), {"code": 10008, "message": "Unknown Message"})
            return NS(author=self.cog.bot.user, pinned=False, content="🔒 Locked",
                      delete=self.channels[10].get_partial_message(mid).delete)
        for ch in self.channels.values():
            ch.fetch_message.side_effect = lookup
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

    def mock_rules(self):
        self.rules = []
        self.guild.me = NS(guild_permissions=NS(manage_guild=True))
        self.cog.bot.user = NS(id=99)
        self.cog.bot.get_guild = lambda _: self.guild
        async def create(**kwargs):
            rule = NS(id=47, creator_id=99, exempt_role_ids=set(), exempt_channel_ids=set(), **kwargs)
            rule.delete = AsyncMock(side_effect=lambda **kw: self.rules.remove(rule))
            self.rules.append(rule)
            return rule
        self.guild.create_automod_rule = AsyncMock(side_effect=create)
        self.guild.fetch_automod_rules = AsyncMock(side_effect=lambda: list(self.rules))
        self.guild.fetch_automod_rule = AsyncMock(side_effect=lambda i: next(r for r in self.rules if r.id == i))

    async def test_global_rollout_single_notice_and_unlock(self):
        self.mock_rules()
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
            rule, = self.rules
            self.guild.fetch_automod_rule.assert_awaited_once_with(47)
            await self.cog.lock_command(self.msg, True)
            rule.delete.assert_awaited_once()
            self.messages[1010].delete.assert_awaited_once()
            self.assertFalse(locked(self.config))
        with patch.dict("os.environ", BOSS_LOCK_GUILDS="1, *, 2"):
            self.assertTrue(enabled(2))
            self.assertFalse(enabled(3))

    async def test_automod_exact_commands_and_ownership(self):
        for prefix in ("w", "g", "o", "?", "$", ".", "!!", "x+y", "a.b", "#", "o-"):
            rule = re.compile(display_pattern(prefix))
            for ok in ("OwObOss", "owo boss", prefix+"boss", prefix+"  BOSS  ", " \tOwO   boss "):
                self.assertTrue(rule.fullmatch(ok))
            for bad in ("boss", "owo boss t", "please owo boss", "xboss", "h boss lock",
                        "owo boss i", "owobossi", prefix+" BOSS I", prefix+"bossi", prefix+"boss t", prefix+"boss tickets"):
                self.assertFalse(rule.fullmatch(bad))
        self.mock_rules()
        self.config["boss_lock"] = self.expiry
        self.cog.bot.user = NS(id=99)
        self.cog.bot.get_guild = lambda _: self.guild
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="g"):
            self.assertTrue(await self.cog.enable_rule(self.guild, self.config, self.expiry))
        args = self.guild.create_automod_rule.await_args.kwargs
        own, = self.rules
        staff = NS(id=48, creator_id=21, name=args["name"], delete=AsyncMock())
        self.rules.append(staff)
        await self.cog.lock_command(self.msg, True)
        own.delete.assert_awaited_once()
        staff.delete.assert_not_called()
        self.assertNotIn("helper_rule", self.config)

    def test_default_status_except_safe_first_token(self):
        for prefix in ("w", "o", "g", "a.b", "+", "?!"):
            pattern = re.compile(display_pattern(prefix))
            for p in ("owo", prefix):
                for base in (p+"boss", p.upper()+"  BoSs"):
                    for suffix in ("", " a", "\tA  ", " b", " random", " xyz", " fight", " a?", " a i",
                                   " a second time", " info", " inspect", " inventory", " ticketed", " i!"):
                        self.assertIsNotNone(pattern.search("  "+base+suffix))
                    for suffix in ("a", " i", "i", " i extra", " t extra", " t", " ticket", " tickets test"):
                        self.assertIsNone(pattern.search(base+suffix))
                    self.assertIsNone(pattern.search("please use "+base+" a"))
        self.assertIsNone(re.search(display_pattern("w"), "gboss a"))

    async def test_v035_upgrade_preserves_lock_sticky_and_foreign_rules(self):
        self.mock_rules()
        channel = self.sticky_setup()
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="w"):
            with patch("cogs.boss_automod.display_pattern", return_value=r"(?i)^\s*(?:owo|w)\s*boss(?:\s+a)?\s*$"):
                await self.cog.enable_rule(self.guild, self.config, self.expiry)
            old, = self.rules
            staff = NS(id=48, creator_id=21, name=old.name, trigger=old.trigger, delete=AsyncMock())
            self.rules.append(staff)
            await self.cog.refresh_lock_sticky(1, self.config)
            self.cog.queue_reconciliation(self.guild, self.config, self.expiry)
            await asyncio.gather(*self.cog._recovery_tasks)
            old.delete.assert_awaited_once()
            staff.delete.assert_not_called()
            self.assertEqual(len(self.rules), 2)
            self.assertEqual(self.rules[-1].trigger.regex_patterns, [display_pattern("w")])
            self.assertTrue(self.config["helper_rule"]["verified"])
            self.assertEqual(self.config["boss_lock"], self.expiry)
            self.assertEqual(self.config["lock_notices"]["20"]["id"], 1020)
            channel.send.assert_awaited_once()

    async def test_status_argument_fallback_only_removes_verified_owo_response(self):
        self.config["boss_lock"] = self.expiry
        self.msg.content = "owoboss b anything"
        await self.cog.on_message(self.msg)
        self.assertNotIn(self.msg.id, self.messages)
        await self.cog.observe_display(1, 10, 111, self.card(mid=111))
        self.messages[111].delete.assert_awaited_once()
        # Even if the initial event was status, don't remove a changed inspection page.
        self.fetch.side_effect = lambda *args: dict(self.card(mid=112), content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn")
        await self.cog.observe_display(1, 10, 112, self.card(mid=112))
        self.assertNotIn(112, self.messages)

    async def test_upgrade_leaves_changed_rule_alone_without_creating_a_duplicate(self):
        self.mock_rules()
        self.sticky_setup()
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="w"):
            with patch("cogs.boss_automod.display_pattern", return_value=r"(?i)^\s*(?:owo|w)\s*boss(?:\s+a)?\s*$"):
                await self.cog.enable_rule(self.guild, self.config, self.expiry)
            original, = self.rules
            original.trigger.regex_patterns = ["changed-by-staff"]
            self.cog.queue_reconciliation(self.guild, self.config, self.expiry)
            await asyncio.gather(*self.cog._recovery_tasks)
            original.delete.assert_not_called()
            self.guild.create_automod_rule.assert_awaited_once()
            self.assertFalse(self.config["helper_rule"].get("verified"))
            self.assertTrue(locked(self.config))

    async def test_rule_readback_rejects_drift_and_disabled_rules(self):
        self.mock_rules()
        self.config["boss_lock"] = self.expiry
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"):
            self.assertTrue(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            rule, = self.rules
            for changes in (dict(enabled=False), dict(exempt_role_ids={2}), dict(exempt_channel_ids={3}),
                            dict(event_type=None), dict(actions=[]), dict(id=77)):
                with patch.multiple(rule, **changes):
                    self.assertFalse(await self.cog.enable_rule(self.guild, self.config, self.expiry))
                    self.assertFalse(self.config["helper_rule"].get("verified"))
            self.config["helper_rule"].pop("id")
            self.assertTrue(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            self.guild.create_automod_rule.assert_awaited_once()
            self.assertEqual(self.config["helper_rule"]["id"], rule.id)
        rule.delete.side_effect = None
        await self.cog.lock_command(self.msg, True)
        self.assertIn("cleanup pending", self.reply.await_args.args[1])
        self.assertIn("helper_rule", self.config)

    async def test_restart_replaces_only_legacy_inventory_rule_then_expires(self):
        self.mock_rules()
        self.config.update(boss_lock=self.expiry, moderated_expiry=self.expiry)
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"), patch(
                "cogs.boss_automod.get_guild_owo_prefix", return_value="w"):
            legacy = r"(?i)^\s*(?:owo|w)\s*boss(?:\s*i)?\s*$"
            with patch("cogs.boss_automod.display_pattern", return_value=legacy):
                self.assertTrue(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            old, = self.rules
            self.cog.queue_reconciliation(self.guild, self.config, self.expiry)
            self.assertFalse(self.config["helper_rule"].get("verified"))
            await asyncio.gather(*self.cog._recovery_tasks)
            old.delete.assert_awaited_once()
            current, = self.rules
            self.assertEqual(current.trigger.regex_patterns, [display_pattern("w")])
            self.assertTrue(self.config["helper_rule"]["verified"])
            self.cog.queue_reconciliation(self.guild, self.config, self.expiry)
            await asyncio.gather(*self.cog._recovery_tasks)
            self.assertEqual(self.guild.create_automod_rule.await_count, 2)
            with patch("time.time", return_value=self.expiry + 1):
                await self.cog.expire_unresolved(1, self.expiry)
            current.delete.assert_awaited_once()
            self.assertFalse(self.rules)
            self.assertNotIn("helper_rule", self.config)

    async def test_replacement_retires_prior_rule_during_maintenance(self):
        self.mock_rules()
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"):
            await self.cog.lock_command(self.msg, False)
            old, = self.rules
            new_occurrence(self.config)
            self.config["active_boss_expires_at"] += 600
            with patch("cogs.boss_automod.asyncio.sleep", side_effect=asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await self.cog.maintain_locks()
            old.delete.assert_awaited_once()
            self.assertFalse(self.rules)
            self.assertNotIn("helper_rule", self.config)

    async def test_denied_or_full_rule_slots(self):
        self.mock_rules()
        self.config["boss_lock"] = self.expiry
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"):
            self.guild.me.guild_permissions.manage_guild = False
            self.assertFalse(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            self.assertIn("Manage Server", self.config["automod_problem"])
            self.guild.me.guild_permissions.manage_guild = True
            self.rules.extend([NS(trigger=NS(type=bg.discord.AutoModRuleTriggerType.keyword)) for _ in range(6)])
            self.assertFalse(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            self.assertIn("slot", self.config["automod_problem"])
            self.guild.create_automod_rule.assert_not_called()
            self.rules.clear()
            self.guild.fetch_automod_rule.side_effect = bg.discord.HTTPException(
                NS(status=400, reason="Bad Request"), {"code": 50035, "message": "Invalid Form Body"})
            self.assertFalse(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            self.assertIn("50035", self.config["automod_problem"])
            self.assertFalse(self.config["helper_rule"].get("verified"))

    async def test_recovery_does_not_duplicate_untracked_own_rule_or_touch_staff(self):
        self.mock_rules()
        self.config["boss_lock"] = self.expiry
        with patch.dict("os.environ", BOSS_AUTOMOD_GUILDS="1"):
            await asyncio.gather(*(self.cog.enable_rule(self.guild, self.config, self.expiry) for _ in range(4)))
            self.guild.create_automod_rule.assert_awaited_once()
            rule, = self.rules
            self.config.pop("helper_rule")
            self.assertFalse(await self.cog.enable_rule(self.guild, self.config, self.expiry))
            self.guild.create_automod_rule.assert_awaited_once()
            rule.delete.assert_not_called()

    async def test_cleanup_leaves_foreign_or_pinned_messages_alone(self):
        channel = self.sticky_setup()
        for msg in (NS(author=NS(id=1000), pinned=False), NS(author=self.cog.bot.user, pinned=True)):
            msg.delete, msg.content = AsyncMock(), "🔒 Locked"
            channel.fetch_message = AsyncMock(return_value=msg)
            await self.cog.retire_notices(1, {"20": {"id": 500}})
            msg.delete.assert_not_called()

    async def test_unconfirmed_delete_is_not_reported(self):
        self.channels[10].fetch_message.side_effect = None
        await self.cog.lock_command(self.msg, False)
        self.assertIn("No boss cards removed", self.channels[10].send.await_args.args[0])
        self.assertEqual(self.config["lock_cleanup"]["failed"], 1)

    async def test_all_channels_and_deep_active_thread_on_recovery(self):
        self.config.update(boss_lock=self.expiry, reconciled_expiry=self.expiry)
        channel = self.channels[20]
        empty = [NS(id=cid, guild=self.guild, permissions_for=channel.permissions_for) for cid in range(40, 80)]
        self.guild.text_channels = empty + [self.channels[30]]
        self.guild.active_threads = AsyncMock(return_value=[channel])
        async def history(**kwargs):
            self.assertIsNone(kwargs["limit"])
            self.assertEqual(kwargs["after"].timestamp(), self.expiry - 3600)
            self.assertTrue(kwargs["oldest_first"])
            for i in range(300):
                yield NS(author=NS(id=900), id=i)
        async def thread(**kwargs):
            for i in range(65):
                yield NS(author=NS(id=bg.OWO_BOT_ID), id=200+i)
            async for item in history(**kwargs):
                yield item
        for ch in empty:
            ch.history = Mock(side_effect=history)
        channel.history = Mock(side_effect=thread)
        with patch.object(bg, "message_to_raw_data", side_effect=lambda m: self.card(cid=20, mid=m.id)) as raw:
            self.assertEqual(await self.cog.reconcile_cards(self.guild, self.config, self.expiry), 65)
            self.assertEqual(raw.call_count, 65)
        report = self.config["lock_cleanup"]
        self.assertEqual(report["scanned"], 41)
        self.assertEqual(report["inaccessible"], [30])
        self.messages[264].delete.assert_awaited_once()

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
                                 f"🔒 Locked until <t:{self.expiry}:t>. Boss cards removed. AutoMod unavailable: disabled by operator.")

    async def test_no_blueprint_no_inventory_deletion_or_false_success(self):
        for k in ("generated_boss_command", "blueprint_verified_expiry", "generated_boss_bound_expiry"):
            self.config.pop(k)
        self.channels[10].permissions_for.return_value.manage_messages = False
        await self.cog.on_message(self.msg)
        self.assertTrue(locked(self.config))
        self.assertEqual(self.channels[10].send.await_args.args[0],
                         f"🔒 Locked until <t:{self.expiry}:t>. No boss cards removed. AutoMod unavailable: disabled by operator.")
        await self.cog.send_lock_notice(self.channels[10], self.config)
        self.assertNotIn(1010, self.messages)
        session = bg.BossSession(99, 20)
        session.expiry, session.trigger_id = self.expiry, 200
        data = dict(self.card(cid=20, mid=201), content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn",
                    components=[{"label":"1/3"}], attachments=[{"url":"https://fixture.invalid/pig.png"}])
        self.assertFalse(await self.cog.observe_display(1, 20, 201, data, session))
        self.assertNotIn(201, self.messages)

    def sticky_setup(self, cid=20):
        self.config.update(channel_id=cid, boss_lock=self.expiry, moderated_expiry=self.expiry)
        self.cog.bot.user = NS(id=99)
        self.cog.bot.get_guild = lambda i: self.guild if i == 1 else None
        return self.channels[cid]

    async def test_lock_elsewhere_uses_one_configured_sticky_even_with_decision_sticky_off(self):
        self.config.update(channel_id=20, decision_sticky_disabled=True)
        await self.cog.lock_command(self.msg, False)
        channel = self.channels[20]
        content = channel.send.await_args.args[0]
        self.assertIn(f"<t:{self.expiry}:R>", content)
        self.assertIn("1/12345 2/23456 3/34567", content)
        await asyncio.gather(*(self.cog.refresh_lock_sticky(1, self.config) for _ in range(15)))
        channel.send.assert_awaited_once()
        await self.cog.lock_command(self.msg, True)
        self.messages[1020].delete.assert_awaited_once()
        self.assertNotIn("lock_notices", self.config)

    async def test_inspection_generates_sticky_then_cross_channel_log_edits_hp(self):
        channel = self.sticky_setup()
        for k in ("generated_boss_bound_expiry", "blueprint_verified_expiry", "generated_boss_command"):
            self.config.pop(k)
        await self.cog.refresh_lock_sticky(1, self.config)
        self.assertIn("owo boss i", channel.send.await_args.args[0])
        session = bg.BossSession(1, 20)
        session.expiry = self.expiry
        session.page_texts = session.titles = {"1": "cow", "2": "cat", "3": "pig"}
        session.page_texts = {int(i): v for i, v in session.titles.items()}
        session.hp_by_page = {1: "100", 2: "200", 3: "300"}
        session.max_by_page = {1: 150, 2: 250, 3: 350}
        with patch.dict(bg.active_sessions, {20: session}), patch.object(
                bg, "split_boss_blocks", side_effect=lambda t: [t]), patch.object(
                bg, "parse_boss", side_effect=lambda t: dict(part=t, exact=True)):
            await self.cog.finish_generator(channel, session)
        edit = self.messages[1020].edit
        self.assertIn("-hp 100/150 200/250 300/350 -m", edit.await_args.kwargs["content"])
        uuid = "483ee741-5dbf-4aa8-acdc-a8dd9a4e5914"
        self.cog.freshest_battle_log_hp = AsyncMock(return_value=bg.BattleLogHP(
            uuid=uuid, timestamp_ms=session.started_ms + 1, initial_hp=(100, 200, 300),
            final_hp=(0, 80, 140), enemy_names=("cow", "cat", "pig")))
        data = self.card(cid=10, mid=500)
        data["components"] = [{"url": f"https://owobot.com/battle-log?uuid={uuid}"}]
        await self.cog.refresh_generated_boss_command_from_logs(1, 10, 500, data)
        self.assertIn("-hp 0/150 80/250 140/350 -m", edit.await_args.kwargs["content"])
        channel.send.assert_awaited_once()
        self.assertEqual(edit.await_count, 2)

    async def test_stale_or_unknown_sticky_shows_inspection_hint(self):
        channel = self.sticky_setup()
        self.config["generated_boss_bound_expiry"] -= 1
        await self.cog.refresh_lock_sticky(1, self.config)
        self.assertNotIn("-hp", channel.send.await_args.args[0])
        self.config.update(generated_boss_bound_expiry=self.expiry, generated_boss_unknown=[1])
        await self.cog.refresh_lock_sticky(1, self.config)
        self.assertNotIn(1020, self.messages)
        self.assertIn("owo boss i", channel.send.await_args.args[0])

    async def test_chat_cooldown_and_pinned_message(self):
        channel = self.sticky_setup()
        await self.cog.refresh_lock_sticky(1, self.config)
        row = self.config["lock_notices"]["20"]
        self.msg.channel, self.msg.content, self.msg.id = channel, "hello", 2000
        for _ in range(24):
            await self.cog.on_message(self.msg)
        await self.cog.refresh_lock_sticky(1, self.config)
        channel.send.assert_awaited_once()
        live = NS(id=1020, content=row["content"], author=self.cog.bot.user, pinned=True, delete=AsyncMock())
        channel.fetch_message = AsyncMock(return_value=live)
        row["at"] -= 130
        await self.cog.refresh_lock_sticky(1, self.config)
        live.delete.assert_not_called()
        live.pinned = False
        row["chat"] = 12
        channel.send.return_value = NS(id=2100)
        await asyncio.gather(*(self.cog.refresh_lock_sticky(1, self.config) for _ in range(3)))
        live.delete.assert_awaited_once()
        self.assertEqual(channel.send.await_count, 2)
        self.assertEqual(self.config["lock_notices"]["20"]["id"], 2100)

    async def test_sticky_restart_manual_deletion_and_expiry(self):
        channel = self.sticky_setup()
        await self.cog.refresh_lock_sticky(1, self.config)
        self.config = self.cog.cooldown_config["1"] = copy.deepcopy(self.config)
        missing = channel.fetch_message.side_effect
        channel.fetch_message = AsyncMock(return_value=NS(
            author=self.cog.bot.user, content="stale", pinned=False))
        self.cog.queue_reconciliation(self.guild, self.config, self.expiry)
        await asyncio.gather(*self.cog._recovery_tasks)
        channel.send.assert_awaited_once()
        self.messages[1020].edit.assert_awaited_once()
        channel.fetch_message.side_effect = bg.discord.NotFound(
            NS(status=404, reason="Not Found"), {"code": 10008, "message": "Unknown Message"})
        channel.send.return_value = NS(id=3020)
        await self.cog.on_raw_message_delete(NS(guild_id=1, channel_id=20, message_id=1020))
        with patch("cogs.boss_automod.asyncio.sleep", side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await self.cog.maintain_locks()
        self.assertEqual(channel.send.await_count, 2)
        channel.fetch_message.side_effect = missing
        with patch("time.time", return_value=self.expiry+1):
            await self.cog.expire_unresolved(1, self.expiry)
        self.messages[3020].delete.assert_awaited_once()
        self.assertFalse(locked(self.config))

    async def test_sticky_forbidden_does_not_spam_and_replacement_retries_cleanup(self):
        channel = self.sticky_setup()
        denied = bg.discord.Forbidden(NS(status=403, reason="Forbidden"), "Denied")
        channel.send.side_effect = denied
        for _ in range(10):
            self.assertFalse(await self.cog.refresh_lock_sticky(1, self.config))
        channel.send.assert_awaited_once()
        self.cog._notice_retry.clear()
        channel.send.side_effect = None
        await self.cog.refresh_lock_sticky(1, self.config)
        channel.get_partial_message(1020).delete.side_effect = denied
        new_occurrence(self.config)
        await self.cog.retire_notices(1, {})
        self.assertIn("1020", self.config["retired_lock_notices"])
        self.messages[1020].delete.side_effect = None
        await self.cog.retire_notices(1, {})
        self.assertNotIn("retired_lock_notices", self.config)

    async def test_sticky_independent_guilds_and_cross_guild_rejection(self):
        channel = self.sticky_setup()
        other = copy.deepcopy(self.config)
        self.cog.cooldown_config["2"] = other
        self.assertFalse(await self.cog.refresh_lock_sticky(2, other))
        other["channel_id"] = 30
        self.channels[30].guild = NS(id=2)
        other.pop("blueprint_verified_expiry")
        await asyncio.gather(self.cog.refresh_lock_sticky(1, self.config),
                             self.cog.refresh_lock_sticky(2, other))
        self.assertIn("-hp", channel.send.await_args.args[0])
        self.assertNotIn("-hp", self.channels[30].send.await_args.args[0])
        self.assertEqual(list(other["lock_notices"]), ["30"])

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
        self.assertFalse(await self.cog.observe_display(1, 10, 201, data, session))
        remember(self.config, 10, 201, self.expiry, "inventory")
        self.assertEqual(await self.cog.sweep_cards(1, self.expiry), 0)
        self.assertNotIn(201, self.messages)
        self.assertNotIn(991, self.messages)
        for content in ("You defeated a guild boss!", "Mailbox", "Battle result", "Your team", "You dealt 12"):
            other = dict(data, content=data["content"] + " " + content, id="202")
            await self.cog.observe_display(1, 10, 202, other, session)
        self.assertNotIn(202, self.messages)
        self.assertFalse(await self.cog.observe_display(1, 10, 199, dict(data, id="199"), session))
        for raw in (dict(self.card(), author={"id": "1"}), dict(self.card(), content="Guild Boss Defeated!"),
                    dict(self.card(), content=self.card()["content"] + " Mailbox"),
                    dict(self.card(), content=self.card()["content"] + " 2/3 boss tickets!"),
                    dict(self.card(), content=self.card()["content"] + f" <t:{self.expiry+1}:R>")):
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
        self.msg.content = "? boss i extra"
        with patch.dict(bg.active_sessions, {}), patch.object(bg, "get_guild_owo_prefix", return_value="?"):
            await self.cog.on_message(self.msg)
            self.assertEqual(bg.active_sessions[10].expiry, self.expiry)
            data = self.card(mid=240)
            data.update(content="## Lvl 30 Epic Pig\n### Staff **Wear:** worn", components=[{"label":"1/3"}],
                        attachments=[{"url":"https://fixture.invalid/pig.png"}])
            message = NS(author=NS(id=bg.OWO_BOT_ID, bot=True), guild=self.guild, channel=self.channels[10], id=240)
            self.fetch.side_effect = lambda *args: data
            with patch.object(bg, "message_to_raw_data", return_value=data), patch.object(
                    self.cog, "detect_hp_from_raw", return_value=("123", 1.0)), patch.object(
                    bg, "process_boss_page", new_callable=AsyncMock) as process:
                await self.cog.on_message(message)
                process.assert_awaited_once()
            self.assertNotIn(240, self.messages)
            self.assertIn(10, bg.active_sessions)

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
