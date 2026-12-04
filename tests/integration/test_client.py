"""Real asyncio loopback sessions, never a connection to an appliance."""

import asyncio
import unittest
from unittest.mock import patch

from custom_components.haier_smartair2_local.protocol import (
    Busy,
    Client,
    Command,
    CommandRejected,
    Fan,
    Mode,
    NotReady,
    SessionError,
    Timing,
    UncertainResult,
    UnsupportedCommand,
)
from tests.simulator import Simulator
from tests.synthetic import IDENTITY, OTHER_IDENTITY


def timing(**overrides):
    options = dict(
        connect_timeout=0.1,
        response_timeout=0.12,
        min_gap=0.001,
        heartbeat=0.25,
        stale_after=0.55,
        backoff_min=0.015,
        backoff_max=0.06,
        cleanup_timeout=0.1,
        queue_limit=8,
    )
    options.update(overrides)
    return Timing(**options)


async def until(predicate, timeout=1.5):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.002)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sim = Simulator()
        self.port = await self.sim.start()
        self.clients = []

    async def asyncTearDown(self):
        for client in self.clients:
            await client.stop()
        await self.sim.stop()
        await asyncio.sleep(0)

    def client(
        self,
        *,
        power=False,
        trial=False,
        temperature_trial=False,
        fan_trial=False,
        combined_trial=False,
        swing_trial=False,
        mode_trial=False,
        non_heat_temperature_trial=False,
        expanded_mode_trial=False,
        **options,
    ):
        client = Client(
            "127.0.0.1",
            IDENTITY,
            port=self.port,
            allow_power_commands=power,
            hardware_power_trial=trial,
            allow_temperature_trial=temperature_trial,
            allow_fan_trial=fan_trial,
            allow_combined_trial=combined_trial,
            allow_swing_trial=swing_trial,
            allow_mode_trial=mode_trial,
            allow_non_heat_temperature_trial=non_heat_temperature_trial,
            allow_expanded_mode_trial=expanded_mode_trial,
            timing=timing(**options),
        )
        self.clients.append(client)
        return client

    async def ready(self, *, power=False, **options):
        client = self.client(power=power, **options)
        await client.start()
        await client.wait_ready(1.0)
        return client

    async def test_invalid_timing_and_endpoints(self):
        for options in (
            {"connect_timeout": 0},
            {"heartbeat": float("nan")},
            {"stale_after": 0.1},
            {"backoff_max": 0.001},
            {"queue_limit": True},
            {"queue_limit": 0},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                timing(**options)
        for host, port in (("", self.port), (123, self.port), ("127.0.0.1", 0)):
            with self.subTest(host=host, port=port), self.assertRaises(ValueError):
                Client(host, IDENTITY, port=port)
        with self.assertRaises(UnsupportedCommand):
            Client("simulator.invalid", IDENTITY, allow_power_commands=True)

    async def test_explicit_trial_endpoint_gate(self):
        for host, port in (
            ("device.invalid", 56800),
            ("8.8.8.8", 56800),
            ("192.168.10.2", 1234),
            ("192.168.0.0", 56800),
            ("192.168.255.255", 56800),
        ):
            with self.assertRaises(UnsupportedCommand):
                Client(
                    host, IDENTITY, port=port, allow_power_commands=True, hardware_power_trial=True
                )
        with self.assertRaises(UnsupportedCommand):
            Client("192.168.10.2", IDENTITY, allow_power_commands=True)
        client = Client(
            "192.168.10.2", IDENTITY, allow_power_commands=True, hardware_power_trial=True
        )
        self.assertFalse(client.power_control_available)  # no network traffic

    async def test_trial_preflight_power_readback(self):
        client = await self.ready(power=True, trial=True, heartbeat=2, stale_after=3)
        self.assertTrue(client.power_control_available)
        self.assertEqual(self.sim.requests, [(Command.QUERY, 0)])
        for desired in (True, False):
            state = await client.set_power(desired)
            self.assertEqual(state.power, desired)
            self.assertEqual(state.airflow_word, 3)
            self.assertEqual(state.target_temperature, 23)
        self.assertEqual(
            [cmd for cmd, _ in self.sim.requests],
            [
                Command.QUERY,
                Command.QUERY,
                Command.ON,
                Command.QUERY,
                Command.QUERY,
                Command.OFF,
                Command.QUERY,
            ],
        )
        await client.set_power(False)
        self.assertEqual(sum(cmd is Command.OFF for cmd, _ in self.sim.requests), 1)

    async def test_trial_fresh_state_blocks_unsupported_profile(self):
        client = await self.ready(power=True, trial=True)
        self.sim.mode = 1  # change not yet pushed
        with self.assertRaises(UnsupportedCommand):
            await client.set_power(True)
        self.assertFalse(client.power_control_available)
        self.assertTrue(all(cmd is Command.QUERY for cmd, _ in self.sim.requests))

    async def test_trial_preflight_timeout_never_writes(self):
        client = await self.ready(power=True, trial=True)
        self.sim.only_push = True
        with self.assertRaises(SessionError):
            await client.set_power(True)
        self.assertTrue(all(cmd is Command.QUERY for cmd, _ in self.sim.requests))

    async def test_trial_postflight_timeout_never_replays(self):
        client = await self.ready(power=True, trial=True, heartbeat=2, stale_after=3)

        def fail_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.power:
                self.sim.only_push = True

        self.sim.before_reply = fail_readback
        with self.assertRaises(UncertainResult):
            await client.set_power(True)
        self.assertTrue(self.sim.power)
        self.assertEqual(sum(cmd is Command.ON for cmd, _ in self.sim.requests), 1)

    async def test_trial_detects_unrelated_mutation(self):
        client = await self.ready(power=True, trial=True)
        self.sim.change_swing_on_power = True
        with self.assertRaises(CommandRejected):
            await client.set_power(True)
        self.assertEqual(sum(cmd is Command.ON for cmd, _ in self.sim.requests), 1)

    async def test_trial_rejects_concurrent_power(self):
        client = await self.ready(power=True, trial=True, heartbeat=2, stale_after=3)
        self.sim.delay = 0.02
        first = asyncio.create_task(client.set_power(True))
        await until(lambda: client._power_lock.locked())
        with self.assertRaises(Busy):
            await client.set_power(False)
        await first
        self.assertTrue(self.sim.power)
        self.assertFalse(any(cmd is Command.OFF for cmd, _ in self.sim.requests))

    async def ready_temperature(self):
        self.sim.power = True
        return await self.ready(
            power=True, trial=True, temperature_trial=True, heartbeat=2, stale_after=3
        )

    async def test_temperature_mutation_requires_explicit_gate(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_temperature_trial=True)
        client = await self.ready(power=True, trial=True)
        with self.assertRaises(UnsupportedCommand):
            await client.set_target_temperature(24)
        self.assertFalse(client.temperature_control_available)
        self.assertTrue(all(cmd is Command.QUERY for cmd, _ in self.sim.requests))

    async def test_temperature_trial_exact_mask_and_readback(self):
        client = await self.ready_temperature()
        self.sim.flags_extra = 0x10
        self.assertTrue(client.temperature_control_available)
        for desired in (24, 23, 16, 30, 22, 25, 23):
            actual = await client.set_target_temperature(desired)
            self.assertEqual(actual.target_temperature, desired)
            self.assertEqual(actual.airflow_word, 3)
            self.assertTrue(actual.power)
            self.assertEqual(self.sim.group_frames[-1][28:30], b"\x00\x01")
        self.assertEqual(
            [cmd for cmd, _ in self.sim.requests],
            [Command.QUERY] + [Command.QUERY, Command.GROUP_SET, Command.QUERY] * 7,
        )
        await client.set_target_temperature(23)
        self.assertEqual(len(self.sim.group_frames), 7)
        for invalid in (15, 31, 23.0, True):
            with self.assertRaises(UnsupportedCommand):
                await client.set_target_temperature(invalid)
        self.assertEqual(len(self.sim.group_frames), 7)

    async def test_temperature_trial_preflight_blocks_other_settings(self):
        client = await self.ready_temperature()
        for attr, value in (
            ("power", False),
            ("mode", 1),
            ("fan", 2),
            ("swing", 1),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 8),
            ("target", 31),
        ):
            original = getattr(self.sim, attr)
            setattr(self.sim, attr, value)
            with self.assertRaises(UnsupportedCommand):
                await client.set_target_temperature(24)
            self.assertFalse(client.temperature_control_available)
            setattr(self.sim, attr, original)
        self.assertFalse(self.sim.group_frames)

    async def test_temperature_trial_does_not_replay_collateral_change(self):
        client = await self.ready_temperature()
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 1)
        self.assertFalse(client.temperature_control_available)

    async def test_temperature_trial_preflight_timeout(self):
        client = await self.ready_temperature()
        self.sim.only_push = True
        with self.assertRaises(SessionError):
            await client.set_target_temperature(24)
        self.assertFalse(self.sim.group_frames)

    async def test_temperature_trial_uncertain_reply_no_replay(self):
        client = await self.ready_temperature()

        def fail_reply():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.only_push = True

        self.sim.before_reply = fail_reply
        with self.assertRaises(UncertainResult):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_temperature_trial_postflight_timeout_no_replay(self):
        client = await self.ready_temperature()

        def fail_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.target == 24:
                self.sim.only_push = True

        self.sim.before_reply = fail_readback
        with self.assertRaises(UncertainResult):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_temperature_trial_postflight_mismatch(self):
        client = await self.ready_temperature()

        def change_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.target == 24:
                self.sim.swing = 1

        self.sim.before_reply = change_readback
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_temperature_and_power_share_mutation_lock(self):
        client = await self.ready_temperature()
        self.sim.delay = 0.02
        pending = asyncio.create_task(client.set_target_temperature(24))
        await until(lambda: client._power_lock.locked())
        with self.assertRaises(Busy):
            await client.set_power(False)
        await pending
        self.assertTrue(self.sim.power)

    async def ready_fan(self, *, combined=False):
        self.sim.power = True
        return await self.ready(
            power=True,
            trial=True,
            temperature_trial=True,
            fan_trial=True,
            combined_trial=combined,
            heartbeat=2,
            stale_after=3,
        )

    async def test_fan_trial_requires_new_consent(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_fan_trial=True)
        client = await self.ready_temperature()
        with self.assertRaises(UnsupportedCommand):
            await client.set_fan(Fan.HIGH)
        self.assertFalse(client.fan_control_available)
        self.assertFalse(self.sim.group_frames)

    async def test_fan_trial_exact_mask_and_readback(self):
        client = await self.ready_fan()
        self.sim.flags_extra = 0x10
        self.sim.target = 25
        for fan in (Fan.HIGH, Fan.AUTO, Fan.LOW, Fan.MEDIUM):
            actual = await client.set_fan(fan)
            self.assertEqual(actual.fan, fan)
            self.assertEqual(actual.target_temperature, 25)
            self.assertEqual(actual.airflow_word, 3)
            self.assertTrue(actual.power)
            self.assertTrue(client.fan_control_available)
            self.assertEqual(client.temperature_control_available, fan is Fan.MEDIUM)
            self.assertEqual(
                self.sim.group_frames[-1][24:36], bytes((0, fan, 0, 3, 0, 1, 0, 0, 0, 0, 0, 9))
            )
        self.assertEqual(
            [cmd for cmd, _ in self.sim.requests],
            [Command.QUERY] + [Command.QUERY, Command.GROUP_SET, Command.QUERY] * 4,
        )
        await client.set_fan(Fan.MEDIUM)
        for invalid in (0, True, 4, "high", None):
            with self.assertRaises(UnsupportedCommand):
                await client.set_fan(invalid)
        self.assertEqual(len(self.sim.group_frames), 4)

    async def test_fan_trial_preflight_blocks_other_settings(self):
        client = await self.ready_fan()
        for attr, value in (
            ("power", False),
            ("mode", 1),
            ("fan", 4),
            ("swing", 1),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 8),
            ("target", 31),
        ):
            original = getattr(self.sim, attr)
            setattr(self.sim, attr, value)
            with self.assertRaises(UnsupportedCommand):
                await client.set_fan(Fan.HIGH)
            self.assertFalse(client.fan_control_available)
            setattr(self.sim, attr, original)
        self.assertFalse(self.sim.group_frames)

    async def test_fan_trial_rejection_or_collateral_change(self):
        client = await self.ready_fan()
        self.sim.reject_fan = True
        with self.assertRaises(CommandRejected):
            await client.set_fan(Fan.HIGH)
        self.sim.reject_fan = False
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_fan(Fan.HIGH)
        self.assertEqual(len(self.sim.group_frames), 2)
        self.assertFalse(client.fan_control_available)

    async def test_fan_trial_uncertain_reply_no_replay(self):
        client = await self.ready_fan()

        def fail_reply():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.only_push = True

        self.sim.before_reply = fail_reply
        with self.assertRaises(UncertainResult):
            await client.set_fan(Fan.HIGH)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_fan_trial_postflight_timeout_no_replay(self):
        client = await self.ready_fan()

        def fail_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.fan == Fan.HIGH:
                self.sim.only_push = True

        self.sim.before_reply = fail_readback
        with self.assertRaises(UncertainResult):
            await client.set_fan(Fan.HIGH)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_fan_trial_postflight_mismatch(self):
        client = await self.ready_fan()

        def change_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.fan == Fan.HIGH:
                self.sim.target = 24

        self.sim.before_reply = change_readback
        with self.assertRaises(CommandRejected):
            await client.set_fan(Fan.HIGH)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_fan_power_temperature_share_mutation_lock(self):
        client = await self.ready_fan()
        self.sim.delay = 0.02
        pending = asyncio.create_task(client.set_fan(Fan.HIGH))
        await until(lambda: client._power_lock.locked())
        with self.assertRaises(Busy):
            await client.set_power(False)
        with self.assertRaises(Busy):
            await client.set_target_temperature(24)
        with self.assertRaises(Busy):
            await client.set_fan(Fan.LOW)
        await pending
        self.assertTrue(self.sim.power)

    async def test_combined_trial_requires_new_consent(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_combined_trial=True)
        client = await self.ready_fan()
        await client.set_fan(Fan.HIGH)
        self.assertFalse(client.temperature_control_available)
        self.assertFalse(client.power_control_available)
        with self.assertRaises(UnsupportedCommand):
            await client.set_target_temperature(24)
        with self.assertRaises(UnsupportedCommand):
            await client.set_power(False)
        self.assertEqual(len(self.sim.group_frames), 1)
        self.assertTrue(self.sim.power)

    async def test_combined_temperature_preserves_each_fan_and_power(self):
        client = await self.ready_fan(combined=True)
        self.sim.flags_extra = 0x10
        for fan in (Fan.HIGH, Fan.AUTO, Fan.LOW, Fan.MEDIUM):
            await client.set_fan(fan)
            self.assertTrue(client.temperature_control_available)
            self.assertTrue(client.power_control_available)
            for target in (24, 23):
                actual = await client.set_target_temperature(target)
                self.assertEqual(
                    (actual.fan, actual.target_temperature, actual.airflow_word, actual.power),
                    (fan, target, 3, True),
                )
                self.assertEqual(
                    self.sim.group_frames[-1][24:36],
                    bytes((0, fan, 0, 3, 0, 1, 0, 0, 0, 0, 0, target - 16)),
                )
            count = len(self.sim.group_frames)
            await client.set_target_temperature(23)
            self.assertEqual(len(self.sim.group_frames), count)
            off = await client.set_power(False)
            self.assertFalse(off.power)
            self.assertEqual((off.fan, off.target_temperature, off.airflow_word), (fan, 23, 3))
            self.assertTrue(client.power_control_available)
            self.assertFalse(client.temperature_control_available)
            self.assertFalse(client.fan_control_available)
            on = await client.set_power(True)
            self.assertTrue(on.power)
            self.assertEqual((on.fan, on.target_temperature, on.airflow_word), (fan, 23, 3))
            self.assertTrue(client.temperature_control_available)

    async def test_combined_invalid_profile_blocks_nonmedium_writes(self):
        client = await self.ready_fan(combined=True)
        await client.set_fan(Fan.HIGH)
        for attr, value in (
            ("mode", 1),
            ("swing", 1),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 8),
            ("target", 31),
            ("fan", 4),
        ):
            original = getattr(self.sim, attr)
            setattr(self.sim, attr, value)
            with self.assertRaises(UnsupportedCommand):
                await client.set_target_temperature(24)
            with self.assertRaises(UnsupportedCommand):
                await client.set_power(False)
            setattr(self.sim, attr, original)
        self.assertEqual(len(self.sim.group_frames), 1)
        self.assertTrue(self.sim.power)

    async def test_combined_temperature_rejects_changed_fan_reply(self):
        client = await self.ready_fan(combined=True)
        await client.set_fan(Fan.HIGH)

        def collateral():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.fan = Fan.AUTO

        self.sim.before_reply = collateral
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def test_combined_temperature_rejects_changed_fan_readback(self):
        client = await self.ready_fan(combined=True)
        await client.set_fan(Fan.HIGH)

        def collateral():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.target == 24:
                self.sim.fan = Fan.AUTO

        self.sim.before_reply = collateral
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def test_combined_temperature_uncertainty_no_replay(self):
        client = await self.ready_fan(combined=True)
        await client.set_fan(Fan.HIGH)

        def fail_reply():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.only_push = True

        self.sim.before_reply = fail_reply
        with self.assertRaises(UncertainResult):
            await client.set_target_temperature(24)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def ready_swing(self):
        self.sim.power = True
        return await self.ready(
            power=True,
            trial=True,
            temperature_trial=True,
            fan_trial=True,
            combined_trial=True,
            swing_trial=True,
            heartbeat=2,
            stale_after=3,
        )

    async def ready_mode(self, **overrides):
        self.sim.power = True
        self.sim.target = 24
        self.sim.fan = 3
        self.sim.swing = 0
        self.sim.mode = 0
        return await self.ready(
            power=True,
            trial=True,
            temperature_trial=True,
            fan_trial=True,
            combined_trial=True,
            swing_trial=True,
            mode_trial=True,
            heartbeat=2,
            stale_after=3,
            **overrides,
        )

    async def test_mode_trial_roundtrip_and_other_controls(self):
        client = await self.ready_mode()
        for mode in (Mode.DRY, Mode.COOL, Mode.HEAT, Mode.SMART):
            self.assertTrue(client.mode_control_available)
            actual = await client.set_mode(mode)
            self.assertEqual(
                (
                    actual.mode,
                    actual.fan,
                    actual.target_temperature,
                    actual.airflow_word,
                    actual.power,
                ),
                (mode, Fan.AUTO, 24, 0, True),
            )
            self.assertEqual(
                self.sim.group_frames[-1][22:36],
                bytes((0, mode.value, 0, 3, 0, 0, 0, 1, 0, 0, 0, 0, 0, 8)),
            )
            self.assertEqual(client.temperature_control_available, mode is Mode.HEAT)
            self.assertEqual(client.fan_control_available, mode is Mode.HEAT)
            self.assertEqual(client.swing_control_available, mode is Mode.HEAT)
        count = len(self.sim.group_frames)
        for mutation in (
            client.set_target_temperature(25),
            client.set_fan(Fan.HIGH),
            client.set_swing(3),
        ):
            with self.assertRaises(UnsupportedCommand):
                await mutation
        self.assertEqual(len(self.sim.group_frames), count)
        await client.set_mode(Mode.SMART)
        self.assertEqual(len(self.sim.group_frames), count)
        await client.set_power(False)
        self.assertFalse(client.mode_control_available)
        with self.assertRaises(UnsupportedCommand):
            await client.set_mode(Mode.COOL)
        with self.assertRaises(UnsupportedCommand):
            await client.set_power(True, expected_mode=Mode.COOL)
        self.assertFalse(self.sim.power)
        await client.set_power(True, expected_mode=Mode.SMART)
        self.assertTrue(client.mode_control_available)
        self.assertEqual(self.sim.mode, 0)

    async def test_non_heat_temperature_requires_consent_and_preserves_known_profile(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_non_heat_temperature_trial=True)
        old = await self.ready_mode()
        await old.set_mode(Mode.DRY)
        self.assertFalse(old.temperature_control_available)
        with self.assertRaises(UnsupportedCommand):
            await old.set_target_temperature(25)
        await old.stop()
        client = await self.ready_mode(non_heat_temperature_trial=True)
        for mode in (Mode.COOL, Mode.DRY):
            # IR-reported combinations: only the target may change in a group.
            self.sim.mode = mode.value
            for fan in Fan:
                self.sim.fan = fan.value
                self.sim.swing = fan.value
                await client.query()
                for target in (16, 30, 23):
                    self.assertTrue(client.temperature_control_available)
                    before = len(self.sim.group_frames)
                    result = await client.set_target_temperature(target, expected_mode=mode)
                    self.assertEqual(
                        (
                            result.mode,
                            result.fan,
                            result.airflow_word,
                            result.target_temperature,
                            result.power,
                        ),
                        (mode, fan, fan.value, target, True),
                    )
                    self.assertEqual(len(self.sim.group_frames), before + 1)
                    self.assertEqual(
                        self.sim.group_frames[-1][22:36],
                        bytes(
                            (
                                0,
                                mode.value,
                                0,
                                fan.value,
                                0,
                                fan.value,
                                0,
                                1,
                                0,
                                0,
                                0,
                                0,
                                0,
                                target - 16,
                            )
                        ),
                    )
                self.assertFalse(client.fan_control_available)
                self.assertFalse(client.swing_control_available)
                await client.set_power(False)
                self.assertFalse(client.temperature_control_available)
                with self.assertRaises(UnsupportedCommand):
                    await client.set_target_temperature(25)
                state = await client.set_power(True, expected_mode=mode)
                self.assertEqual(
                    (state.mode, state.target_temperature, state.fan, state.airflow_word),
                    (mode, 23, fan, fan.value),
                )
            with self.assertRaises(UnsupportedCommand):
                await client.set_fan(Fan.HIGH)
            with self.assertRaises(UnsupportedCommand):
                await client.set_swing(3)

    async def test_non_heat_temperature_manual_mode_changes_retain_setpoint(self):
        client = await self.ready_mode(non_heat_temperature_trial=True)
        await client.set_mode(Mode.COOL)
        await client.set_target_temperature(19)
        self.assertEqual(client.mode_choices, (Mode.HEAT, Mode.COOL, Mode.DRY))
        with self.assertRaises(UnsupportedCommand):
            await client.set_mode(Mode.SMART)
        for mode in (Mode.DRY, Mode.HEAT, Mode.COOL):
            state = await client.set_mode(mode)
            self.assertEqual((state.mode, state.target_temperature), (mode, 19))
        await client.set_target_temperature(24)
        state = await client.set_mode(Mode.SMART)
        self.assertEqual(state.mode, Mode.SMART)
        self.assertFalse(client.temperature_control_available)
        count = len(self.sim.group_frames)
        with self.assertRaises(UnsupportedCommand):
            await client.set_target_temperature(25)
        self.assertEqual(len(self.sim.group_frames), count)

    async def test_non_heat_temperature_rejects_bad_profiles_and_changed_mode(self):
        client = await self.ready_mode(non_heat_temperature_trial=True)
        await client.set_mode(Mode.COOL)
        count = len(self.sim.group_frames)
        for field, value in (
            ("mode", 3),
            ("mode", 0),
            ("mode", 9),
            ("fan", 4),
            ("swing", 4),
            ("target", 31),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 2),
            ("power", False),
        ):
            oldvalue = getattr(self.sim, field)
            setattr(self.sim, field, value)
            await client.query()
            self.assertFalse(client.temperature_control_available)
            with self.assertRaises(UnsupportedCommand):
                await client.set_target_temperature(25)
            setattr(self.sim, field, oldvalue)
            await client.query()
        with self.assertRaises(UnsupportedCommand):
            await client.set_target_temperature(25, expected_mode=Mode.DRY)
        self.assertEqual(len(self.sim.group_frames), count)

    async def test_non_heat_temperature_readback_rejects_collateral_mode_change(self):
        client = await self.ready_mode(non_heat_temperature_trial=True)
        await client.set_mode(Mode.COOL)

        def change_on_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.target == 25:
                self.sim.mode = Mode.DRY.value

        self.sim.before_reply = change_on_readback
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(25)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def test_non_heat_temperature_reply_rejects_collateral_swing_change(self):
        client = await self.ready_mode(non_heat_temperature_trial=True)
        await client.set_mode(Mode.DRY)
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(25)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def ready_expanded(self):
        client = await self.ready_mode(non_heat_temperature_trial=True, expanded_mode_trial=True)
        self.sim.mode = Mode.HEAT.value
        self.sim.power = False
        self.sim.fan = Fan.MEDIUM.value
        self.sim.target = 23
        self.sim.swing = 3
        await client.query()
        return client

    async def test_expanded_modes_from_off_and_online_retaining_settings(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_expanded_mode_trial=True)
        client = await self.ready_expanded()
        expected_modes = {Mode.HEAT, Mode.COOL, Mode.DRY, Mode.SMART}
        self.assertEqual(set(client.mode_choices), expected_modes)
        for mode in (Mode.COOL, Mode.DRY, Mode.SMART, Mode.HEAT):
            self.assertFalse(client.snapshot.state.power)
            start = len(self.sim.requests)
            result = await client.set_mode(mode, expected_power=False)
            self.assertEqual(
                (
                    result.power,
                    result.mode,
                    result.target_temperature,
                    result.fan,
                    result.airflow_word,
                ),
                (True, mode, 23, Fan.MEDIUM, 3),
            )
            self.assertEqual(
                [cmd for cmd, _ in self.sim.requests[start:]],
                [Command.QUERY, Command.GROUP_SET, Command.QUERY],
            )
            self.assertTrue(client.power_control_available)
            self.assertEqual(set(client.mode_choices), expected_modes)
            await client.set_power(False)
            self.assertEqual(set(client.mode_choices), expected_modes)
        await client.set_mode(Mode.COOL)
        for mode in (Mode.DRY, Mode.SMART, Mode.HEAT):
            result = await client.set_mode(mode, expected_power=True)
            self.assertEqual(
                (result.mode, result.target_temperature, result.fan, result.airflow_word),
                (mode, 23, Fan.MEDIUM, 3),
            )
        await client.set_power(False)
        with self.assertRaises(UnsupportedCommand):
            await client.set_mode(Mode.COOL, expected_power=True)
        self.assertFalse(client.snapshot.state.power)

    async def test_expanded_cool_and_dry_controls_preserve_mode(self):
        client = await self.ready_expanded()
        for mode in (Mode.COOL, Mode.DRY):
            await client.set_mode(mode)
            for fan in Fan:
                self.assertTrue(client.fan_control_available)
                result = await client.set_fan(fan, expected_mode=mode)
                self.assertEqual((result.mode, result.fan), (mode, fan))
            for swing in range(4):
                self.assertTrue(client.swing_control_available)
                result = await client.set_swing(swing, expected_mode=mode)
                self.assertEqual((result.mode, result.airflow_word), (mode, swing))
            for target in (16, 30, 25):
                result = await client.set_target_temperature(target, expected_mode=mode)
                self.assertEqual(
                    (result.mode, result.target_temperature, result.fan, result.airflow_word),
                    (mode, target, Fan.AUTO, 3),
                )
            await client.set_power(False)
            count = len(self.sim.group_frames)
            for change in (
                client.set_fan(Fan.HIGH),
                client.set_swing(1),
                client.set_target_temperature(25),
            ):
                with self.assertRaises(UnsupportedCommand):
                    await change
            self.assertEqual(len(self.sim.group_frames), count)
        await client.set_mode(Mode.SMART)
        self.assertFalse(client.temperature_control_available)
        self.assertFalse(client.swing_control_available)
        self.assertFalse(client.fan_control_available)
        for change in (
            client.set_fan(Fan.HIGH),
            client.set_swing(0),
            client.set_target_temperature(24),
        ):
            with self.assertRaises(UnsupportedCommand):
                await change

    async def test_expanded_mode_rejects_unknown_settings(self):
        client = await self.ready_expanded()
        for field, invalid in (
            ("mode", 3),
            ("mode", 9),
            ("fan", 4),
            ("swing", 4),
            ("target", 31),
            ("flags_extra", 2),
            ("extra", 1),
            ("word11", 1),
        ):
            old = getattr(self.sim, field)
            setattr(self.sim, field, invalid)
            await client.query()
            self.assertFalse(client.mode_control_available)
            with self.assertRaises(UnsupportedCommand):
                await client.set_mode(Mode.COOL)
            setattr(self.sim, field, old)
        self.assertFalse(self.sim.group_frames)

    async def test_expanded_mode_from_off_rejection_no_hidden_on_or_replay(self):
        client = await self.ready_expanded()
        self.sim.reject_power = True
        start = len(self.sim.requests)
        with self.assertRaises(CommandRejected):
            await client.set_mode(Mode.COOL)
        writes = [cmd for cmd, _ in self.sim.requests[start:] if cmd is not Command.QUERY]
        self.assertEqual(writes, [Command.GROUP_SET])
        self.assertFalse(client.snapshot.state.power)

    async def test_expanded_mode_readback_rejects_normalization(self):
        client = await self.ready_expanded()
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_mode(Mode.DRY)
        self.assertEqual(len(self.sim.group_frames), 1)
        self.assertTrue(client.snapshot.state.power)
        self.assertTrue(client.power_control_available)

    async def test_expanded_mode_readback_timeout_no_replay(self):
        client = await self.ready_expanded()

        def fail_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.mode == Mode.COOL.value:
                self.sim.silence = True

        self.sim.before_reply = fail_readback
        with self.assertRaises(UncertainResult):
            await client.set_mode(Mode.COOL)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_expanded_cool_fan_and_swing_reject_stale_mode(self):
        client = await self.ready_expanded()
        await client.set_mode(Mode.COOL)
        count = len(self.sim.group_frames)
        with self.assertRaises(UnsupportedCommand):
            await client.set_fan(Fan.LOW, expected_mode=Mode.DRY)
        with self.assertRaises(UnsupportedCommand):
            await client.set_swing(1, expected_mode=Mode.DRY)
        self.assertEqual(len(self.sim.group_frames), count)
        self.sim.reject_fan = True
        with self.assertRaises(CommandRejected):
            await client.set_fan(Fan.LOW, expected_mode=Mode.COOL)

    async def test_mode_trial_requires_consent_and_exact_profile(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_mode_trial=True)
        old = await self.ready_swing()
        with self.assertRaises(UnsupportedCommand):
            await old.set_mode(Mode.COOL)
        await old.stop()
        client = await self.ready_mode()
        for invalid in (Mode.FAN, 1, None, True, "auto"):
            with self.assertRaises(UnsupportedCommand):
                await client.set_mode(invalid)
        for field, value in (
            ("mode", 3),
            ("fan", 1),
            ("swing", 3),
            ("target", 25),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 2),
            ("power", False),
        ):
            oldvalue = getattr(self.sim, field)
            setattr(self.sim, field, value)
            await client.query()
            self.assertFalse(client.mode_control_available)
            with self.assertRaises(UnsupportedCommand):
                await client.set_mode(Mode.COOL)
            setattr(self.sim, field, oldvalue)
            await client.query()
        self.assertFalse(self.sim.group_frames)

    async def test_mode_rejection_and_independent_readback(self):
        client = await self.ready_mode()
        self.sim.reject_mode = True
        with self.assertRaises(CommandRejected):
            await client.set_mode(Mode.COOL)
        self.sim.reject_mode = False

        def change_on_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.mode == 1:
                self.sim.fan = 1

        self.sim.before_reply = change_on_readback
        with self.assertRaises(CommandRejected):
            await client.set_mode(Mode.COOL)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def test_mode_reply_collateral_change(self):
        client = await self.ready_mode()
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_mode(Mode.COOL)
        self.assertEqual(len(self.sim.group_frames), 1)
        self.assertFalse(client.mode_control_available)

    async def test_mode_readback_timeout_no_replay(self):
        client = await self.ready_mode()

        def fail_readback():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.mode == 1:
                self.sim.silence = True

        self.sim.before_reply = fail_readback
        with self.assertRaises(UncertainResult):
            await client.set_mode(Mode.COOL)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_mode_uses_shared_mutation_lock(self):
        client = await self.ready_mode()
        self.sim.delay = 0.02
        pending = asyncio.create_task(client.set_mode(Mode.COOL))
        await asyncio.sleep(0)
        with self.assertRaises(Busy):
            await client.set_mode(Mode.DRY)
        with self.assertRaises(Busy):
            await client.set_power(False)
        await pending
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_swing_requires_explicit_new_consent(self):
        with self.assertRaises(UnsupportedCommand):
            Client("127.0.0.1", IDENTITY, allow_swing_trial=True)
        client = await self.ready_fan(combined=True)
        self.assertFalse(client.swing_control_available)
        with self.assertRaises(UnsupportedCommand):
            await client.set_swing(1)
        self.assertFalse(self.sim.group_frames)
        self.sim.swing = 1
        await client.query()
        self.assertFalse(client.temperature_control_available)
        self.assertFalse(client.fan_control_available)

    async def test_swing_trial_retains_other_controls(self):
        client = await self.ready_swing()
        self.sim.flags_extra = 0x10
        self.sim.fan = Fan.HIGH
        self.sim.target = 25
        for swing in (1, 2, 0, 3):
            actual = await client.set_swing(swing)
            self.assertEqual(
                (actual.airflow_word, actual.fan, actual.target_temperature, actual.power),
                (swing, Fan.HIGH, 25, True),
            )
            self.assertEqual(
                self.sim.group_frames[-1][24:36], bytes((0, 0, 0, swing, 0, 1, 0, 0, 0, 0, 0, 9))
            )
            self.assertTrue(client.swing_control_available)
            self.assertTrue(client.temperature_control_available)
            self.assertTrue(client.fan_control_available)
            self.assertTrue(client.power_control_available)
            count = len(self.sim.group_frames)
            await client.set_swing(swing)
            self.assertEqual(len(self.sim.group_frames), count)
            actual = await client.set_target_temperature(24)
            self.assertEqual(
                (actual.airflow_word, actual.fan, actual.target_temperature), (swing, Fan.HIGH, 24)
            )
            actual = await client.set_fan(Fan.AUTO)
            self.assertEqual(
                (actual.airflow_word, actual.fan, actual.target_temperature), (swing, Fan.AUTO, 24)
            )
            off = await client.set_power(False)
            self.assertEqual(
                (off.airflow_word, off.fan, off.target_temperature, off.power),
                (swing, Fan.AUTO, 24, False),
            )
            self.assertTrue(client.power_control_available)
            self.assertFalse(client.swing_control_available)
            on = await client.set_power(True)
            self.assertEqual(
                (on.airflow_word, on.fan, on.target_temperature, on.power),
                (swing, Fan.AUTO, 24, True),
            )
            await client.set_fan(Fan.HIGH)
            await client.set_target_temperature(25)
        for invalid in (-1, 4, True, False, "both", None):
            with self.assertRaises(UnsupportedCommand):
                await client.set_swing(invalid)

    async def test_swing_preflight_rejects_bad_profile(self):
        client = await self.ready_swing()
        for attr, value in (
            ("power", False),
            ("mode", 1),
            ("fan", 4),
            ("swing", 4),
            ("extra", 1),
            ("word11", 1),
            ("flags_extra", 8),
            ("target", 31),
        ):
            original = getattr(self.sim, attr)
            setattr(self.sim, attr, value)
            with self.assertRaises(UnsupportedCommand):
                await client.set_swing(1)
            self.assertFalse(client.swing_control_available)
            setattr(self.sim, attr, original)
        self.assertFalse(self.sim.group_frames)

    async def test_swing_rejection_and_collateral_change(self):
        client = await self.ready_swing()
        self.sim.reject_swing = True
        with self.assertRaises(CommandRejected):
            await client.set_swing(1)
        self.sim.reject_swing = False

        def collateral():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.fan = Fan.AUTO

        self.sim.before_reply = collateral
        with self.assertRaises(CommandRejected):
            await client.set_swing(1)
        self.assertEqual(len(self.sim.group_frames), 2)

    async def test_swing_postflight_mismatch(self):
        client = await self.ready_swing()

        def collateral():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.swing == 1:
                self.sim.target = 24

        self.sim.before_reply = collateral
        with self.assertRaises(CommandRejected):
            await client.set_swing(1)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_swing_uncertain_reply_no_replay(self):
        client = await self.ready_swing()

        def fail_reply():
            if self.sim.requests[-1][0] is Command.GROUP_SET:
                self.sim.only_push = True

        self.sim.before_reply = fail_reply
        with self.assertRaises(UncertainResult):
            await client.set_swing(1)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_swing_postflight_timeout_no_replay(self):
        client = await self.ready_swing()

        def fail_reply():
            if self.sim.requests[-1][0] is Command.QUERY and self.sim.swing == 1:
                self.sim.only_push = True

        self.sim.before_reply = fail_reply
        with self.assertRaises(UncertainResult):
            await client.set_swing(1)
        self.assertEqual(len(self.sim.group_frames), 1)

    async def test_temperature_and_fan_verify_retained_swing(self):
        client = await self.ready_swing()
        await client.set_swing(1)
        self.sim.change_swing_on_temperature = True
        with self.assertRaises(CommandRejected):
            await client.set_target_temperature(24)
        with self.assertRaises(CommandRejected):
            await client.set_fan(Fan.HIGH)
        self.assertEqual(len(self.sim.group_frames), 3)

    async def test_swing_shared_mutation_lock(self):
        client = await self.ready_swing()
        self.sim.delay = 0.02
        pending = asyncio.create_task(client.set_swing(1))
        await until(lambda: client._power_lock.locked())
        with self.assertRaises(Busy):
            await client.set_power(False)
        with self.assertRaises(Busy):
            await client.set_target_temperature(24)
        with self.assertRaises(Busy):
            await client.set_fan(Fan.HIGH)
        with self.assertRaises(Busy):
            await client.set_swing(2)
        await pending

    async def test_diagnostics_lifecycle_and_idempotence(self):
        client = self.client()
        initial = client.diagnostics()
        self.assertEqual(initial["phase"], "stopped")
        self.assertIsNone(initial["confirmed_state_age_seconds"])
        self.assertIsNone(initial["last_valid_age_seconds"])
        self.assertIsNone(initial["last_tx_age_seconds"])
        with self.assertRaises(NotReady):
            await client.query()
        await client.start()
        await client.start()
        await client.wait_ready()
        self.assertEqual(self.sim.connections, 1)
        diag = client.diagnostics()
        self.assertEqual(diag["phase"], "ready")
        self.assertGreaterEqual(diag["last_valid_age_seconds"], 0)
        self.assertGreaterEqual(diag["last_tx_age_seconds"], 0)
        self.assertGreaterEqual(diag["confirmed_state_age_seconds"], 0)
        self.assertNotIn(IDENTITY, repr(diag))
        self.assertNotIn("127.0.0.1", repr(diag))
        unsubscribe = client.subscribe(lambda snapshot: None)
        unsubscribe()
        unsubscribe()
        await client.stop()
        await client.stop()
        self.assertEqual(client.diagnostics()["phase"], "stopped")
        self.assertFalse(client.diagnostics()["available"])

    async def test_connect_timeout_never_leaks_endpoint(self):
        client = self.client(connect_timeout=0.02)

        async def blocked_connect(*args, **kwargs):
            await asyncio.Future()

        with patch("asyncio.open_connection", blocked_connect):
            await client.start()
            await until(lambda: client.diagnostics()["timeouts"] >= 1)
            self.assertEqual(client.diagnostics()["last_failure"], "connect_timeout")
            self.assertFalse(client.snapshot.available)
            await client.stop()
        self.assertEqual(self.sim.connections, 0)
        self.assertEqual(client.diagnostics()["phase"], "stopped")

    async def test_unknown_initial_profile_does_not_synchronize(self):
        self.sim.mode = 255
        client = self.client()
        await client.start()
        await until(lambda: client.diagnostics()["protocol_errors"] >= 1)
        self.assertFalse(client.snapshot.available)
        self.assertEqual(client.diagnostics()["last_failure"], "protocol")
        self.sim.mode = 2
        await until(lambda: client.snapshot.available)
        self.assertGreaterEqual(client.diagnostics()["reconnections"], 1)

    async def test_stale_session_blocks_query_before_tx(self):
        client = await self.ready()
        before = len(self.sim.requests)
        # Simulate monotonic elapsed time without waiting 45 production seconds.
        session = client._session
        self.assertIsNotNone(session)
        session.last_valid -= 60
        with self.assertRaises(NotReady):
            await client.query()
        self.assertFalse(client.snapshot.available)
        self.assertEqual(client.diagnostics()["last_failure"], "stale")
        self.assertEqual(len(self.sim.requests), before)
        await until(lambda: client.snapshot.available)

    async def test_sync_and_ir_push_and_duplicate_suppression(self):
        self.sim.fragment = True
        client = self.client()
        events = []
        unsubscribe = client.subscribe(events.append)
        await client.start()
        result = await client.wait_ready()
        self.assertTrue(result.available)
        self.assertEqual(result.state.target_temperature, 23)
        self.assertEqual(self.sim.requests, [(Command.QUERY, 0)])
        self.sim.target = 24
        self.sim.power = True
        await self.sim.push()
        await until(lambda: client.snapshot.state.target_temperature == 24)
        self.assertTrue(client.snapshot.state.power)
        count = len(events)
        await self.sim.push()
        await asyncio.sleep(0.02)
        self.assertEqual(len(events), count)
        unsubscribe()

    async def test_startup_report_allows_readonly_synchronization(self):
        self.sim.startup_report = True
        self.sim.fragment = True
        client = await self.ready(heartbeat=2, stale_after=3)
        self.assertTrue(client.snapshot.available)
        self.assertEqual(client.snapshot.state.target_temperature, 23)
        self.assertEqual(self.sim.connections, 1)
        self.assertEqual(self.sim.requests, [(Command.QUERY, 0)])
        self.assertEqual(client.diagnostics()["auxiliary_reports"], 1)
        self.assertEqual(client.diagnostics()["protocol_errors"], 0)
        # The report follows the fragmented initial reply/push on the same TCP stream.
        await self.sim.report()
        await until(lambda: client.diagnostics()["auxiliary_reports"] == 2)
        before = client.snapshot
        freshness = client._session.last_valid
        await self.sim.report()
        await until(lambda: client.diagnostics()["auxiliary_reports"] == 3)
        self.assertEqual(client.snapshot, before)
        self.assertEqual(client._session.last_valid, freshness)

    async def test_auxiliary_report_cannot_synchronize_or_answer_query(self):
        self.sim.startup_report = True
        self.sim.report_only = True
        client = self.client(response_timeout=0.1, backoff_min=0.05, backoff_max=0.1)
        await client.start()
        await until(lambda: client.diagnostics()["auxiliary_reports"] >= 2)
        self.assertFalse(client.snapshot.available)
        await until(lambda: client.diagnostics()["timeouts"] >= 1)
        self.assertFalse(client.snapshot.available)
        self.assertEqual(client.diagnostics()["protocol_errors"], 0)
        self.sim.report_only = False
        await client.wait_ready(1.0)
        self.assertTrue(client.snapshot.available)

    async def test_power_candidates_restricted_to_loopback(self):
        # Constructor rejects a non-loopback synthetic address; never connects.
        with self.assertRaises(UnsupportedCommand):
            Client("192.0.2.1", IDENTITY, allow_power_commands=True)

    async def test_default_no_power_commands(self):
        client = await self.ready()
        with self.assertRaises(UnsupportedCommand):
            await client.set_power(True)
        self.assertEqual(self.sim.requests, [(Command.QUERY, 0)])

    async def test_serialized_commands_power_and_wrap(self):
        client = await self.ready(power=True, heartbeat=2, stale_after=3)
        on = await client.set_power(True)
        self.assertTrue(on.power)
        self.assertEqual(on.airflow_word, 3)
        # Repeated desired value is a no-op.
        before = len(self.sim.requests)
        await client.set_power(True)
        self.assertEqual(len(self.sim.requests), before)
        off, query = await asyncio.gather(client.set_power(False), client.query())
        self.assertFalse(off.power)
        self.assertFalse(query.power)
        for _ in range(260):
            await client.query()
        seqs = [seq for _, seq in self.sim.requests]
        self.assertEqual(seqs, [i & 255 for i in range(len(seqs))])
        self.assertEqual(
            [cmd for cmd, _ in self.sim.requests if cmd != Command.QUERY], [Command.ON, Command.OFF]
        )
        self.assertEqual(self.sim.connections, 1)

    async def test_unknown_and_unexpected_reply_cannot_corrupt_state(self):
        client = await self.ready()
        self.sim.send_unexpected = True
        self.sim.target = 25
        result = await client.query()
        self.assertEqual(result.target_temperature, 25)
        self.assertEqual(client.snapshot.state.target_temperature, 25)

    async def test_push_cannot_confirm_mutation_and_no_replay(self):
        client = await self.ready(power=True)
        self.sim.only_push = True
        with self.assertRaises(UncertainResult):
            await client.set_power(True)
        self.assertFalse(client.snapshot.available)
        self.sim.only_push = False
        await until(lambda: client.snapshot.available)
        self.assertTrue(client.snapshot.state.power)
        self.assertEqual(sum(cmd == Command.ON for cmd, _ in self.sim.requests), 1)
        self.assertGreaterEqual(client.snapshot.generation, 2)

    async def test_eof_and_reset_reconnect_without_replay(self):
        client = await self.ready(power=True)
        self.sim.drop_next = True
        with self.assertRaises(UncertainResult):
            await client.set_power(True)
        await until(lambda: client.snapshot.available)
        generation = client.snapshot.generation
        self.sim.reset_next = True
        with self.assertRaises(SessionError):
            await client.query()
        await until(lambda: client.snapshot.available and client.snapshot.generation > generation)
        self.assertEqual(sum(cmd == Command.ON for cmd, _ in self.sim.requests), 1)

    async def test_corrupt_response_marks_unavailable_and_recovers(self):
        client = await self.ready()
        self.sim.bad_next = True
        with self.assertRaises(SessionError):
            await client.query()
        self.assertFalse(client.snapshot.available)
        await until(lambda: client.snapshot.available)
        self.assertGreater(client.snapshot.generation, 1)
        self.assertGreaterEqual(client.diagnostics()["protocol_errors"], 1)

    async def test_wrong_postcondition_and_unrelated_setting(self):
        client = await self.ready(power=True)
        self.sim.reject_power = True
        with self.assertRaises(CommandRejected):
            await client.set_power(True)
        self.assertFalse(client.snapshot.state.power)
        self.sim.reject_power = False
        self.sim.change_swing_on_power = True
        with self.assertRaises(CommandRejected):
            await client.set_power(True)
        self.assertTrue(client.snapshot.state.power)
        self.assertEqual(client.snapshot.state.airflow_word, 1)

    async def test_heartbeat_when_silent(self):
        client = await self.ready()
        self.assertEqual(len(self.sim.requests), 1)
        await until(lambda: len(self.sim.requests) >= 2)
        self.assertTrue(client.snapshot.available)
        self.sim.silence = True
        await until(lambda: not client.snapshot.available)
        self.sim.silence = False
        await until(lambda: client.snapshot.available)
        self.assertTrue(client.snapshot.available)
        self.assertGreaterEqual(client.diagnostics()["timeouts"], 1)

    async def test_periodic_queries_survive_frequent_push_and_peer_idle_timeout(self):
        # Scaled model of the observed hardware FIN after ~one minute without TX.
        self.sim.inbound_idle_timeout = 0.4
        client = await self.ready(heartbeat=0.1, stale_after=0.75)
        loop = asyncio.get_running_loop()
        end = loop.time() + 0.7
        generation = client.snapshot.generation
        while loop.time() < end and not self.sim.idle_closures:
            self.sim.ambient = 18 if self.sim.ambient == 17 else 17
            await self.sim.push()
            await asyncio.sleep(0.025)
        self.assertEqual(self.sim.idle_closures, 0)
        self.assertEqual(self.sim.connections, 1)
        self.assertEqual(client.snapshot.generation, generation)
        self.assertTrue(client.snapshot.available)
        self.assertGreaterEqual(len(self.sim.requests), 5)
        self.assertTrue(all(cmd is Command.QUERY for cmd, _ in self.sim.requests))
        self.assertTrue(
            all(
                0.09 <= b - a < 0.3
                for a, b in zip(self.sim.request_times, self.sim.request_times[1:])
            )
        )

    async def test_frequent_push_cannot_acknowledge_missing_heartbeat_reply(self):
        client = await self.ready(heartbeat=0.1, stale_after=0.75)
        self.sim.only_push = True
        async with asyncio.timeout(1.0):
            while not client.diagnostics()["timeouts"]:
                await self.sim.push()
                await asyncio.sleep(0.02)
        self.assertEqual(client.diagnostics()["last_failure"], "response_timeout")
        self.assertFalse(client.snapshot.available)
        self.assertTrue(all(cmd is Command.QUERY for cmd, _ in self.sim.requests))

    async def test_queue_limit_and_stop_settles_pending(self):
        client = await self.ready(queue_limit=1)
        self.sim.silence = True
        query = asyncio.create_task(client.query())
        await until(lambda: len(self.sim.requests) >= 2)
        with self.assertRaises(Busy):
            await client.query()
        await client.stop()
        with self.assertRaises(SessionError):
            await query
        self.assertFalse(client.snapshot.available)
        with self.assertRaises(NotReady):
            await client.wait_ready(0.1)

    async def test_cancelled_mutation_retires_session_without_replay(self):
        client = await self.ready(power=True)
        self.sim.silence = True
        job = asyncio.create_task(client.set_power(True))
        await until(lambda: any(cmd == Command.ON for cmd, _ in self.sim.requests))
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.assertFalse(client.snapshot.available)
        self.sim.silence = False
        await until(lambda: client.snapshot.available)
        self.assertEqual(sum(cmd == Command.ON for cmd, _ in self.sim.requests), 1)

    async def test_unvalidated_retained_mode_cannot_power_on(self):
        self.sim.mode = 1
        client = await self.ready(power=True)
        with self.assertRaises(UnsupportedCommand):
            await client.set_power(True)
        self.assertEqual(self.sim.requests, [(Command.QUERY, 0)])

    async def test_refused_connection_backoff_and_twenty_lifecycles(self):
        # Stop the simulator listener, retaining its now-refused local port.
        await self.sim.stop()
        client = self.client()
        await client.start()
        await asyncio.sleep(0.16)
        self.assertGreaterEqual(client.connect_attempts, 2)
        self.assertLess(client.connect_attempts, 12)
        await client.stop()
        count = client.connect_attempts
        await asyncio.sleep(0.03)
        self.assertEqual(client.connect_attempts, count)
        for _ in range(20):
            await client.start()
            await asyncio.sleep(0)
            await client.stop()
        self.assertFalse(client.snapshot.available)
        names = {t.get_name() for t in asyncio.all_tasks() if not t.done()}
        self.assertNotIn("smartair2-supervisor", names)
        self.assertNotIn("smartair2-reader", names)

    async def test_wrong_identity_never_ready(self):
        self.sim.identity = OTHER_IDENTITY
        client = self.client()
        await client.start()
        with self.assertRaises(NotReady):
            await client.wait_ready(0.12)
        self.assertFalse(client.snapshot.available)

    async def test_two_devices_isolated(self):
        other = Simulator(identity=OTHER_IDENTITY)
        port = await other.start()
        client1 = await self.ready()
        client2 = Client("127.0.0.1", OTHER_IDENTITY, port=port, timing=timing())
        self.clients.append(client2)
        try:
            await client2.start()
            await client2.wait_ready()
            self.sim.target = 24
            other.target = 26
            await asyncio.gather(self.sim.push(), other.push())
            await until(lambda: client1.snapshot.state.target_temperature == 24)
            await until(lambda: client2.snapshot.state.target_temperature == 26)
            await self.sim.disconnect()
            await until(lambda: not client1.snapshot.available)
            self.assertTrue(client2.snapshot.available)
        finally:
            await client2.stop()
            await other.stop()

    async def test_only_push_during_sync_never_ready(self):
        self.sim.only_push = True
        client = self.client()
        await client.start()
        with self.assertRaises(NotReady):
            await client.wait_ready(0.16)
        self.assertFalse(client.snapshot.available)

    async def test_late_response_cannot_replay_or_overwrite_new_session(self):
        client = await self.ready(power=True)
        self.sim.delay = 0.25
        with self.assertRaises(UncertainResult):
            await client.set_power(True)
        self.assertFalse(client.snapshot.available)
        self.sim.delay = 0
        self.sim.target = 26
        await until(lambda: client.snapshot.available)
        generation = client.snapshot.generation
        await asyncio.sleep(0.2)
        self.assertGreaterEqual(client.snapshot.generation, generation)
        self.assertEqual(client.snapshot.state.target_temperature, 26)
        self.assertEqual(sum(cmd == Command.ON for cmd, _ in self.sim.requests), 1)

    async def test_cancelled_queued_command_sends_nothing(self):
        client = await self.ready(power=True)
        self.sim.delay = 0.04
        query = asyncio.create_task(client.query())
        await until(lambda: len(self.sim.requests) >= 2)
        job = asyncio.create_task(client.set_power(True))
        await asyncio.sleep(0)
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        await query
        self.assertEqual([cmd for cmd, _ in self.sim.requests], [Command.QUERY] * 2)

    async def test_twenty_connected_start_stop_cycles(self):
        client = self.client()
        for _ in range(20):
            await client.start()
            await client.wait_ready()
            await client.stop()
            self.assertFalse(client.snapshot.available)
        await until(lambda: not self.sim.writers)
        names = {t.get_name() for t in asyncio.all_tasks() if not t.done()}
        self.assertNotIn("smartair2-supervisor", names)
        self.assertNotIn("smartair2-reader", names)

    async def test_callback_failure_does_not_stop_reader(self):
        client = self.client()

        def bad_callback(_snapshot):
            raise RuntimeError("synthetic consumer failure")

        remove = client.subscribe(bad_callback)
        await client.start()
        await client.wait_ready()
        self.sim.target = 25
        await self.sim.push()
        await until(lambda: client.snapshot.state.target_temperature == 25)
        self.assertGreaterEqual(client.callback_errors, 2)
        remove()

    async def test_injected_eof_and_reset_do_not_spin(self):
        class FaultReader:
            def __init__(self, fail):
                self.reads = 0
                self.fail = fail

            async def read(self, _size):
                self.reads += 1
                if self.fail:
                    raise ConnectionResetError("synthetic reset")
                return b""

        class FakeWriter:
            def write(self, _data):
                pass

            async def drain(self):
                await asyncio.sleep(0)

            def close(self):
                pass

            async def wait_closed(self):
                pass

        for fail in (False, True):
            readers = []
            starts = []

            async def connect(*_args):
                starts.append(asyncio.get_running_loop().time())
                reader = FaultReader(fail)
                readers.append(reader)
                return reader, FakeWriter()

            client = self.client(backoff_min=0.02, backoff_max=0.04)
            with patch("asyncio.open_connection", side_effect=connect):
                await client.start()
                await asyncio.sleep(0.15)
                await client.stop()
            self.assertGreaterEqual(len(starts), 2)
            self.assertLessEqual(len(starts), 8)
            self.assertTrue(all(b - a >= 0.018 for a, b in zip(starts, starts[1:])))
            counts = [reader.reads for reader in readers]
            # Stop can cancel the final newly created reader before its first
            # read. A completed fault must read exactly once, never retry.
            self.assertTrue(all(count == 1 for count in counts[:-1]), counts)
            self.assertIn(counts[-1], (0, 1), counts)
            self.assertFalse(client.snapshot.available)

    async def test_sixty_second_virtual_backoff_for_eof_and_reset(self):
        class FaultReader:
            def __init__(self, fails):
                self.reads = 0
                self.fails = fails

            async def read(self, _size):
                self.reads += 1
                if self.fails:
                    raise ConnectionResetError("synthetic reset")
                return b""

        class FakeWriter:
            def write(self, _data):
                pass

            async def drain(self):
                await asyncio.sleep(0)

            def close(self):
                pass

            async def wait_closed(self):
                pass

        for fails in (False, True):
            with self.subTest(reset=fails):
                elapsed = 0.0
                starts = []
                waits = []
                readers = []
                done = asyncio.Event()
                client = self.client(backoff_min=1.0, backoff_max=30.0)

                async def connect(*_args):
                    starts.append(elapsed)
                    reader = FaultReader(fails)
                    readers.append(reader)
                    return reader, FakeWriter()

                async def virtual_wait(delay):
                    nonlocal elapsed
                    waits.append(delay)
                    elapsed += delay
                    if elapsed >= 60:
                        # Block here so stop cannot race a newly started reader.
                        done.set()
                        await asyncio.Future()
                    else:
                        await asyncio.sleep(0)

                with (
                    patch("asyncio.open_connection", side_effect=connect),
                    patch.object(client, "_wait_backoff", side_effect=virtual_wait),
                    patch("random.uniform", return_value=1.0),
                ):
                    await client.start()
                    await asyncio.wait_for(done.wait(), 1)
                    await client.stop()
                self.assertEqual(starts, [0, 1, 3, 7, 15, 31])
                self.assertEqual(waits, [1, 2, 4, 8, 16, 30])
                self.assertEqual([reader.reads for reader in readers], [1] * 6)
                self.assertFalse(client.snapshot.available)
