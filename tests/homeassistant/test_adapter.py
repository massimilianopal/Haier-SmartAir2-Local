"""Test the adapter against HA Core using the official fixture package."""

import asyncio
import json
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.haier_smartair2_local import connection, const
from custom_components.haier_smartair2_local.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.haier_smartair2_local.protocol import Client, Command, Timing
from tests.integration.test_client import until
from tests.simulator import Simulator
from tests.synthetic import IDENTITY, OTHER_IDENTITY

DATA = {
    CONF_HOST: "127.0.0.1",
    CONF_MAC: IDENTITY,
    const.CONF_PROFILE: const.REFERENCE_PROFILE,
}
TITLE = "Synthetic climate"


def make_entry(hass: HomeAssistant, data=None, *, identity=IDENTITY):
    entry = MockConfigEntry(domain=const.DOMAIN, title=TITLE, unique_id=identity, data=data or DATA)
    entry.add_to_hass(hass)
    return entry


async def setup_entry(hass: HomeAssistant):
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def entity_id(hass, entry):
    entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entries) == 1
    return entries[0].entity_id


async def user_flow(hass):
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return result


async def reconfigure(hass, entry, host, **options):
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: host, **options}
    )


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({CONF_HOST: "192.168.10.2"}, "hardware_validation_pending"),
        ({CONF_HOST: "8.8.8.8"}, "invalid_host"),
        ({CONF_HOST: "device.local"}, "invalid_host"),
        ({CONF_MAC: "not-a-mac"}, "invalid_mac"),
        ({CONF_MAC: "FFFFFFFFFFFF"}, "invalid_mac"),
        ({CONF_MAC: "010000000001"}, "invalid_mac"),
    ],
)
async def test_validation_never_connects(hass, changes, error):
    flow = await user_flow(hass)
    with patch.object(connection, "build_client") as build:
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {**DATA, **changes}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    build.assert_not_called()


async def test_setup_blocks_physical_entry(hass):
    entry = make_entry(hass, {**DATA, CONF_HOST: "192.168.10.2"})
    with patch.object(connection, "build_client") as build:
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    build.assert_not_called()


async def test_lan_requires_confirmed_private_address_and_disabled_legacy(hass):
    lan_data = {
        **DATA,
        CONF_HOST: "192.168.10.2",
        const.CONF_LAN_CONFIRMED: True,
    }
    legacy = MockConfigEntry(domain=const.LEGACY_DOMAIN, title="Synthetic legacy")
    legacy.add_to_hass(hass)
    flow = await user_flow(hass)
    with patch.object(connection, "build_client") as build:
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], lan_data)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "legacy_integration_active"}
    build.assert_not_called()
    entry = make_entry(hass, lan_data)
    with patch.object(connection, "build_client") as build:
        assert not await hass.config_entries.async_setup(entry.entry_id)
    build.assert_not_called()
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_lan_factory_is_query_only_when_legacy_disabled(hass):
    legacy = MockConfigEntry(
        domain=const.LEGACY_DOMAIN,
        disabled_by=config_entries.ConfigEntryDisabler.USER,
        state=ConfigEntryState.NOT_LOADED,
    )
    legacy.add_to_hass(hass)
    lan_data = {
        **DATA,
        CONF_HOST: "192.168.10.2",
        const.CONF_LAN_CONFIRMED: True,
    }
    endpoint = connection.Endpoint.from_data(lan_data)
    assert endpoint.data() == lan_data
    lease = connection.reserve(hass, endpoint)
    try:
        # The factory is checked without opening any real LAN socket.
        with patch.object(connection, "Client") as client:
            connection.build_client(endpoint)
        client.assert_called_once_with(
            "192.168.10.2", IDENTITY, port=const.PORT, allow_power_commands=False
        )
    finally:
        lease.release()
    # Direct construction cannot bypass the explicit acknowledgement.
    with pytest.raises(connection.InvalidConfiguration):
        connection.build_client(connection.Endpoint("192.168.10.2", IDENTITY))


async def test_lan_confirmation_never_enables_public_ipv4(hass):
    flow = await user_flow(hass)
    with patch.object(connection, "build_client") as build:
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"],
            {
                **DATA,
                CONF_HOST: "8.8.8.8",
                const.CONF_LAN_CONFIRMED: True,
            },
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_host"}
    build.assert_not_called()


async def test_config_probe_setup_and_duplicate(hass, simulator):
    simulator.startup_report = True
    flow = await user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {**DATA, CONF_MAC: "02:00:00:00:00:01", CONF_NAME: TITLE},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.unique_id == IDENTITY
    assert entry.state is ConfigEntryState.LOADED
    assert simulator.connections == 2  # probe closes before the normal client
    assert len(simulator.writers) == 1
    before = len(simulator.requests)
    flow2 = await user_flow(hass)
    duplicate = await hass.config_entries.flow.async_configure(flow2["flow_id"], DATA)
    assert duplicate["type"] is FlowResultType.ABORT
    assert duplicate["reason"] == "already_configured"
    assert len(simulator.requests) == before
    flow3 = await user_flow(hass)
    same_host = await hass.config_entries.flow.async_configure(
        flow3["flow_id"], {**DATA, CONF_MAC: OTHER_IDENTITY}
    )
    assert same_host["type"] is FlowResultType.ABORT
    assert same_host["reason"] == "endpoint_configured"
    assert len(simulator.requests) == before


async def test_wrong_identity_probe_rejected(hass, simulator):
    flow = await user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**DATA, CONF_MAC: OTHER_IDENTITY}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(const.DOMAIN)
    await until(lambda: not simulator.writers)
    assert not hass.data[const.DOMAIN]


async def test_climate_ir_updates_read_only_and_registry(hass, simulator):
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    initial = hass.states.get(eid)
    assert initial.state == "off"
    assert initial.attributes["current_temperature"] == 17
    assert initial.attributes["reported_target_temperature_c"] == 23
    assert initial.attributes["reported_vertical_oscillation"] is True
    assert initial.attributes["reported_horizontal_oscillation"] is True
    assert initial.attributes["read_only"] is True
    assert initial.attributes["supported_features"] == 0
    assert "temperature" not in initial.attributes
    registry = er.async_get(hass).async_get(eid)
    assert registry.unique_id == f"{IDENTITY}_climate"
    device = dr.async_get(hass).async_get(registry.device_id)
    assert (const.DOMAIN, IDENTITY) in device.identifiers

    simulator.power = True
    simulator.target = 25
    simulator.swing = 2
    await simulator.push()
    await until(lambda: hass.states.get(eid).state == "heat")
    state = hass.states.get(eid)
    assert state.attributes["reported_target_temperature_c"] == 25
    assert state.attributes["reported_vertical_oscillation"] is False
    assert state.attributes["reported_horizontal_oscillation"] is True
    assert state.attributes["hvac_modes"] == ["heat"]
    assert state.attributes["reported_fan"] == "medium"
    assert "hvac_action" not in state.attributes
    for service, data in (
        ("set_hvac_mode", {"hvac_mode": "heat"}),
        ("turn_on", {}),
        ("turn_off", {}),
        ("set_temperature", {"temperature": 24}),
        ("set_fan_mode", {"fan_mode": "low"}),
        ("set_swing_mode", {"swing_mode": "vertical"}),
        ("set_swing_horizontal_mode", {"swing_horizontal_mode": "on"}),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
            )
    assert all(command is Command.QUERY for command, _ in simulator.requests)


async def test_unknown_telemetry_and_confirmed_smart(hass, simulator):
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    simulator.power = True
    simulator.mode = 0  # IR-confirmed SMART
    simulator.ambient = 5
    await simulator.push()
    await until(lambda: hass.states.get(eid).state == "auto")
    assert hass.states.get(eid).attributes["current_temperature"] is None
    assert hass.states.get(eid).attributes["reported_mode"] == "smart"


async def test_availability_reconnect_diagnostics_and_unload(hass, simulator):
    simulator.startup_report = True
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    client = entry.runtime_data.client
    diag = await async_get_config_entry_diagnostics(hass, entry)
    encoded = json.dumps(diag)
    for private in (IDENTITY, DATA[CONF_HOST], TITLE):
        assert private not in encoded
    assert diag["session"]["phase"] == "ready"
    assert diag["session"]["auxiliary_reports"] == 1
    assert diag["session"]["last_valid_age_seconds"] is not None
    assert diag["session"]["last_tx_age_seconds"] is not None
    assert diag["session"]["confirmed_state_age_seconds"] is not None
    simulator.silence = True
    await simulator.disconnect()
    await until(lambda: hass.states.get(eid).state == STATE_UNAVAILABLE)
    assert "reported_target_temperature_c" not in hass.states.get(eid).attributes
    simulator.silence = False
    simulator.power = True
    await until(lambda: hass.states.get(eid).state == "heat")
    assert client.diagnostics()["reconnections"] >= 1
    assert client.diagnostics()["transport_errors"] >= 1
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    await until(lambda: not simulator.writers)
    assert not hass.data[const.DOMAIN]
    assert client.diagnostics()["phase"] == "stopped"
    assert not client.snapshot.available
    assert not any(
        task.get_name() in {"smartair2-reader", "smartair2-supervisor"}
        for task in asyncio.all_tasks()
        if not task.done()
    )


async def test_probe_lease_excludes_both_host_and_identity(hass):
    endpoint = connection.Endpoint.from_data(DATA)
    lease = connection.reserve(hass, endpoint)
    try:
        for candidate in (
            connection.Endpoint(endpoint.host, OTHER_IDENTITY),
            connection.Endpoint("127.0.0.2", endpoint.identity),
        ):
            with pytest.raises(connection.EndpointBusy):
                connection.reserve(hass, candidate)
    finally:
        lease.release()
    second = connection.reserve(hass, endpoint)
    second.release()
    assert not hass.data[const.DOMAIN]


async def test_reconfigure_same_ip_no_duplicate_session(hass, simulator):
    entry = await setup_entry(hass)
    before = simulator.connections
    result = await reconfigure(hass, entry, DATA[CONF_HOST])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert simulator.connections == before


@pytest.mark.parametrize("valid_identity", [True, False])
async def test_reconfigure_new_ip_closes_old_and_rolls_back(
    hass, simulator, monkeypatch, valid_identity
):
    entry = await setup_entry(hass)
    old_client = entry.runtime_data.client
    old_entity = entity_id(hass, entry)
    other = Simulator(identity=IDENTITY if valid_identity else OTHER_IDENTITY)
    other.target = 26
    new_port = await other.start()
    original_factory = connection.build_client
    instances = []

    def factory(endpoint):
        if endpoint.host == "127.0.0.2":
            assert old_client.diagnostics()["phase"] == "stopped"
            instance = Client(
                "127.0.0.1",
                endpoint.identity,
                port=new_port,
                timing=Timing(
                    connect_timeout=0.1,
                    response_timeout=0.1,
                    min_gap=0.005,
                    heartbeat=0.6,
                    stale_after=1.5,
                    backoff_min=0.02,
                    backoff_max=0.05,
                ),
            )
            instances.append(instance)
            return instance
        return original_factory(endpoint)

    monkeypatch.setattr(connection, "build_client", factory)
    try:
        result = await reconfigure(hass, entry, "127.0.0.2")
        if valid_identity:
            assert result["type"] is FlowResultType.ABORT
            assert result["reason"] == "reconfigure_successful"
        else:
            assert result["type"] is FlowResultType.FORM
            assert result["errors"] == {"base": "cannot_connect"}
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.unique_id == IDENTITY
        assert entry.data[CONF_HOST] == ("127.0.0.2" if valid_identity else "127.0.0.1")
        assert entity_id(hass, entry) == old_entity
        assert old_client.diagnostics()["phase"] == "stopped"
        assert instances[0].diagnostics()["phase"] == "stopped"  # probe closed
        if valid_identity:
            assert hass.states.get(old_entity).attributes["reported_target_temperature_c"] == 26
        else:
            assert hass.states.get(old_entity).attributes["reported_target_temperature_c"] == 23
    finally:
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        await other.stop()


async def test_opt_in_and_revoke_power_only(hass, simulator):
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **{const.CONF_POWER_TRIAL: True})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data[const.CONF_POWER_TRIAL] is True
    assert entity_id(hass, entry) == eid
    assert not hass.states.get(eid).attributes["read_only"]
    assert hass.states.get(eid).attributes["hvac_modes"] == ["off", "heat"]
    assert all(cmd is Command.QUERY for cmd, _ in simulator.requests)
    await hass.services.async_call(CLIMATE_DOMAIN, "turn_on", {"entity_id": eid}, blocking=True)
    assert hass.states.get(eid).state == "heat"
    for service, data in (
        ("set_temperature", {"temperature": 24}),
        ("set_hvac_mode", {"hvac_mode": "cool"}),
        ("set_fan_mode", {"fan_mode": "low"}),
        ("set_swing_mode", {"swing_mode": "vertical"}),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
            )
    await hass.services.async_call(CLIMATE_DOMAIN, "turn_off", {"entity_id": eid}, blocking=True)
    assert hass.states.get(eid).state == "off"
    assert hass.states.get(eid).attributes["reported_target_temperature_c"] == 23
    assert hass.states.get(eid).attributes["reported_vertical_oscillation"] is True
    assert hass.states.get(eid).attributes["reported_horizontal_oscillation"] is True
    assert [cmd for cmd, _ in simulator.requests if cmd is not Command.QUERY] == [
        Command.ON,
        Command.OFF,
    ]
    await reconfigure(hass, entry, DATA[CONF_HOST])
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_POWER_TRIAL)
    assert hass.states.get(eid).attributes["read_only"] is True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(CLIMATE_DOMAIN, "turn_on", {"entity_id": eid}, blocking=True)


async def test_temperature_opt_in_guard_and_revoke(hass, simulator):
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **{const.CONF_TEMPERATURE_TRIAL: True})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "temperature_requires_power_trial"}
    result = await reconfigure(
        hass,
        entry,
        DATA[CONF_HOST],
        **{const.CONF_POWER_TRIAL: True, const.CONF_TEMPERATURE_TRIAL: True},
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_TEMPERATURE_TRIAL] is True
    assert hass.states.get(eid).attributes["temperature_trial"] is True
    assert not hass.states.get(eid).attributes["temperature_control_available"]

    async def set_temperature(value):
        return await hass.services.async_call(
            CLIMATE_DOMAIN,
            "set_temperature",
            {"entity_id": eid, "temperature": value},
            blocking=True,
        )

    with pytest.raises(HomeAssistantError):
        await set_temperature(24)
    assert not simulator.group_frames
    await hass.services.async_call(CLIMATE_DOMAIN, "turn_on", {"entity_id": eid}, blocking=True)
    assert hass.states.get(eid).attributes["temperature_control_available"]
    assert hass.states.get(eid).attributes["temperature"] == 23
    await set_temperature(24)
    assert hass.states.get(eid).attributes["temperature"] == 24
    assert len(simulator.group_frames) == 1
    assert hass.states.get(eid).attributes["reported_vertical_oscillation"] is True
    assert hass.states.get(eid).attributes["reported_horizontal_oscillation"] is True
    assert hass.states.get(eid).attributes["min_temp"] == 16
    assert hass.states.get(eid).attributes["max_temp"] == 30
    for target in (16, 30, 25, 23):
        await set_temperature(target)
        assert hass.states.get(eid).attributes["temperature"] == target
        assert hass.states.get(eid).attributes["reported_vertical_oscillation"] is True
        assert hass.states.get(eid).attributes["reported_horizontal_oscillation"] is True
    for invalid in (15, 31, 23.5):
        with pytest.raises(HomeAssistantError):
            await set_temperature(invalid)
    assert len(simulator.group_frames) == 5
    await reconfigure(hass, entry, DATA[CONF_HOST], **{const.CONF_POWER_TRIAL: True})
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_TEMPERATURE_TRIAL)
    assert hass.states.get(eid).attributes["power_only_trial"] is True
    with pytest.raises(HomeAssistantError):
        await set_temperature(23)
    assert len(simulator.group_frames) == 5


async def test_old_temperature_consent_does_not_authorize_extended_trial(hass, simulator):
    entry = make_entry(
        hass,
        {**DATA, const.CONF_POWER_TRIAL: True, "confirm_temperature_trial": True},
    )
    simulator.power = True
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    eid = entity_id(hass, entry)
    assert hass.states.get(eid).attributes["power_only_trial"] is True
    assert hass.states.get(eid).attributes["temperature_trial"] is False
    assert hass.states.get(eid).attributes["temperature_control_available"] is False
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            CLIMATE_DOMAIN,
            "set_temperature",
            {"entity_id": eid, "temperature": 25},
            blocking=True,
        )
    assert not simulator.group_frames
    result = await reconfigure(
        hass,
        entry,
        DATA[CONF_HOST],
        **{const.CONF_POWER_TRIAL: True, const.CONF_TEMPERATURE_TRIAL: True},
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert hass.states.get(eid).attributes["temperature_control_available"] is True
    assert not simulator.group_frames


async def test_fan_opt_in_guard_and_revoke(hass, simulator):
    simulator.power = True
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **{const.CONF_POWER_TRIAL: True, const.CONF_FAN_TRIAL: True}
    )
    assert result["errors"] == {"base": "fan_requires_temperature_trial"}
    controls = {const.CONF_POWER_TRIAL: True, const.CONF_TEMPERATURE_TRIAL: True}
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()

    async def change_fan(value):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, "set_fan_mode", {"entity_id": eid, "fan_mode": value}, blocking=True
        )

    with pytest.raises(HomeAssistantError):
        await change_fan("high")
    assert not simulator.group_frames
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_FAN_TRIAL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_FAN_TRIAL] is True
    assert entity_id(hass, entry) == eid
    assert hass.states.get(eid).attributes["fan_control_available"] is True
    assert set(hass.states.get(eid).attributes["fan_modes"]) == {"high", "medium", "low", "auto"}
    for mode in ("high", "auto", "low", "medium"):
        await change_fan(mode)
        state = hass.states.get(eid)
        assert state.attributes["fan_mode"] == mode
        assert state.attributes["reported_target_temperature_c"] == 23
        assert state.attributes["temperature_control_available"] == (mode == "medium")
        assert state.attributes["reported_vertical_oscillation"] is True
        assert state.attributes["reported_horizontal_oscillation"] is True
    assert len(simulator.group_frames) == 4
    with pytest.raises(HomeAssistantError):
        await change_fan("quiet")
    simulator.swing = 1
    await simulator.push()
    await until(lambda: not hass.states.get(eid).attributes["fan_control_available"])
    with pytest.raises(HomeAssistantError):
        await change_fan("high")
    simulator.swing = 3
    await simulator.push()
    await until(lambda: hass.states.get(eid).attributes["fan_control_available"])
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_FAN_TRIAL)
    assert hass.states.get(eid).attributes["temperature_control_available"] is True
    with pytest.raises(HomeAssistantError):
        await change_fan("high")
    assert len(simulator.group_frames) == 4


async def test_combined_controls_stable_and_separately_revocable(hass, simulator):
    simulator.power = True
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    controls = {const.CONF_POWER_TRIAL: True, const.CONF_TEMPERATURE_TRIAL: True}
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_COMBINED_TRIAL: True}
    )
    assert result["errors"] == {"base": "combined_requires_fan_trial"}
    controls[const.CONF_FAN_TRIAL] = True
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()

    async def call(service, **data):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
        )

    await call("set_fan_mode", fan_mode="high")
    assert not hass.states.get(eid).attributes["temperature_control_available"]
    assert hass.states.get(eid).attributes["hvac_modes"] == ["heat"]
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_COMBINED_TRIAL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_COMBINED_TRIAL] is True
    assert entity_id(hass, entry) == eid
    for fan in ("high", "auto", "low", "medium"):
        await call("set_fan_mode", fan_mode=fan)
        state = hass.states.get(eid)
        assert state.attributes["temperature_control_available"] is True
        assert state.attributes["temperature"] == 23
        assert state.attributes["hvac_modes"] == ["off", "heat"]
        await call("set_temperature", temperature=24)
        state = hass.states.get(eid)
        assert state.attributes["temperature"] == 24
        assert state.attributes["fan_mode"] == fan
        await call("turn_off")
        assert hass.states.get(eid).state == "off"
        assert hass.states.get(eid).attributes["hvac_modes"] == ["off", "heat"]
        await call("turn_on")
        state = hass.states.get(eid)
        assert state.state == "heat"
        assert state.attributes["temperature"] == 24
        assert state.attributes["fan_mode"] == fan
        assert state.attributes["reported_vertical_oscillation"] is True
        assert state.attributes["reported_horizontal_oscillation"] is True
        await call("set_temperature", temperature=23)
    await call("set_fan_mode", fan_mode="auto")
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_COMBINED_TRIAL)
    assert not hass.states.get(eid).attributes["temperature_control_available"]
    assert hass.states.get(eid).attributes["fan_control_available"]
    with pytest.raises(HomeAssistantError):
        await call("set_temperature", temperature=24)
    await call("set_fan_mode", fan_mode="medium")
    assert hass.states.get(eid).attributes["temperature_control_available"] is True


async def test_swing_modes_opt_in_and_keep_other_controls(hass, simulator):
    simulator.power = True
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    controls = {
        const.CONF_POWER_TRIAL: True,
        const.CONF_TEMPERATURE_TRIAL: True,
        const.CONF_FAN_TRIAL: True,
    }
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_SWING_TRIAL: True}
    )
    assert result["errors"] == {"base": "swing_requires_combined_trial"}
    controls[const.CONF_COMBINED_TRIAL] = True
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()

    async def call(service, **data):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
        )

    with pytest.raises(HomeAssistantError):
        await call("set_swing_mode", swing_mode="vertical")
    assert not simulator.group_frames
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_SWING_TRIAL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_SWING_TRIAL] is True
    assert entity_id(hass, entry) == eid
    assert set(hass.states.get(eid).attributes["swing_modes"]) == {
        "off",
        "vertical",
        "horizontal",
        "both",
    }
    for mode, word in (("vertical", 1), ("horizontal", 2), ("off", 0), ("both", 3)):
        await call("set_swing_mode", swing_mode=mode)
        state = hass.states.get(eid)
        assert state.attributes["swing_mode"] == mode
        assert state.attributes["reported_vertical_oscillation"] == bool(word & 1)
        assert state.attributes["reported_horizontal_oscillation"] == bool(word & 2)
        assert state.attributes["temperature"] == 23
        assert state.attributes["fan_mode"] == "medium"
        assert state.attributes["hvac_modes"] == ["off", "heat"]
        await call("set_temperature", temperature=24)
        await call("set_fan_mode", fan_mode="high")
        state = hass.states.get(eid)
        assert state.attributes["swing_mode"] == mode
        assert state.attributes["temperature"] == 24
        assert state.attributes["fan_mode"] == "high"
        await call("turn_off")
        assert hass.states.get(eid).state == "off"
        await call("turn_on")
        assert hass.states.get(eid).attributes["swing_mode"] == mode
        await call("set_temperature", temperature=23)
        await call("set_fan_mode", fan_mode="medium")
    with pytest.raises(HomeAssistantError):
        await call("set_swing_mode", swing_mode="middle")
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_SWING_TRIAL)
    assert not hass.states.get(eid).attributes["swing_control_available"]
    assert hass.states.get(eid).attributes["temperature_control_available"]
    with pytest.raises(HomeAssistantError):
        await call("set_swing_mode", swing_mode="vertical")


async def test_operating_modes_opt_in_and_profile_gate(hass, simulator):
    simulator.power = True
    simulator.mode = 0
    simulator.target = 24
    simulator.fan = 3
    simulator.swing = 0
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    controls = {
        const.CONF_POWER_TRIAL: True,
        const.CONF_TEMPERATURE_TRIAL: True,
        const.CONF_FAN_TRIAL: True,
        const.CONF_COMBINED_TRIAL: True,
    }
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_MODE_TRIAL: True}
    )
    assert result["errors"] == {"base": "mode_requires_swing_trial"}
    controls[const.CONF_SWING_TRIAL] = True
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()

    async def call(service, **data):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
        )

    with pytest.raises(HomeAssistantError):
        await call("set_hvac_mode", hvac_mode="cool")
    assert not simulator.group_frames
    result = await reconfigure(
        hass, entry, DATA[CONF_HOST], **controls, **{const.CONF_MODE_TRIAL: True}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_MODE_TRIAL] is True
    assert entity_id(hass, entry) == eid
    assert set(hass.states.get(eid).attributes["hvac_modes"]) == {
        "off",
        "heat",
        "cool",
        "dry",
        "auto",
    }
    for mode in ("dry", "cool", "heat", "auto"):
        await call("set_hvac_mode", hvac_mode=mode)
        state = hass.states.get(eid)
        assert state.state == mode
        assert state.attributes["mode_control_available"]
        assert state.attributes["reported_target_temperature_c"] == 24
        assert state.attributes["reported_fan"] == "auto"
        assert not state.attributes["reported_vertical_oscillation"]
        assert not state.attributes["reported_horizontal_oscillation"]
        assert state.attributes["temperature_control_available"] == (mode == "heat")
        assert state.attributes["fan_control_available"] == (mode == "heat")
        assert state.attributes["swing_control_available"] == (mode == "heat")
    with pytest.raises(HomeAssistantError):
        await call("set_hvac_mode", hvac_mode="fan_only")
    await call("turn_off")
    assert hass.states.get(eid).state == "off"
    assert hass.states.get(eid).attributes["hvac_modes"] == ["off", "auto"]
    with pytest.raises(HomeAssistantError):
        await call("set_hvac_mode", hvac_mode="cool")
    await call("set_hvac_mode", hvac_mode="auto")
    assert hass.states.get(eid).state == "auto"
    simulator.target = 25
    await simulator.push()
    await until(lambda: not hass.states.get(eid).attributes["mode_control_available"])
    with pytest.raises(HomeAssistantError):
        await call("set_hvac_mode", hvac_mode="heat")
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert not entry.data.get(const.CONF_MODE_TRIAL)
    assert not hass.states.get(eid).attributes["mode_control_available"]


async def test_cool_and_dry_target_temperature(hass, simulator):
    simulator.power = True
    simulator.mode = 0
    simulator.target = 24
    simulator.fan = 3
    simulator.swing = 0
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    controls = {
        const.CONF_POWER_TRIAL: True,
        const.CONF_TEMPERATURE_TRIAL: True,
        const.CONF_FAN_TRIAL: True,
        const.CONF_COMBINED_TRIAL: True,
        const.CONF_SWING_TRIAL: True,
        const.CONF_NON_HEAT_TEMPERATURE_TRIAL: True,
    }
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    assert result["errors"] == {"base": "non_heat_temperature_requires_mode_trial"}
    controls[const.CONF_MODE_TRIAL] = True
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.data[const.CONF_NON_HEAT_TEMPERATURE_TRIAL] is True

    async def call(service, **data):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
        )

    for mode in ("cool", "dry", "heat"):
        await call("set_hvac_mode", hvac_mode=mode)
        for target in (16, 30, 23):
            await call("set_temperature", temperature=target)
            state = hass.states.get(eid)
            assert state.state == mode
            assert state.attributes["temperature"] == target
            assert state.attributes["temperature_control_available"]
            assert state.attributes["reported_fan"] == "auto"
            assert state.attributes["fan_control_available"] == (mode == "heat")
            assert state.attributes["swing_control_available"] == (mode == "heat")
            assert not state.attributes["reported_horizontal_oscillation"]
            assert not state.attributes["reported_vertical_oscillation"]
            assert "auto" not in state.attributes["hvac_modes"]
        await call("turn_off")
        assert hass.states.get(eid).state == "off"
        await call("turn_on")
        assert hass.states.get(eid).state == mode
        assert hass.states.get(eid).attributes["temperature"] == 23
    await call("set_temperature", temperature=24)
    await call("set_hvac_mode", hvac_mode="auto")
    assert not hass.states.get(eid).attributes["temperature_control_available"]
    with pytest.raises(HomeAssistantError):
        await call("set_temperature", temperature=25)
    await call("set_hvac_mode", hvac_mode="dry")
    controls[const.CONF_NON_HEAT_TEMPERATURE_TRIAL] = False
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert not hass.states.get(eid).attributes["temperature_control_available"]
    assert entity_id(hass, entry) == eid


async def test_expanded_modes_from_off_and_non_heat_fan_swing(hass, simulator):
    simulator.power = False
    simulator.mode = 2
    simulator.target = 23
    simulator.fan = 1
    simulator.swing = 3
    entry = await setup_entry(hass)
    eid = entity_id(hass, entry)
    controls = {
        const.CONF_POWER_TRIAL: True,
        const.CONF_TEMPERATURE_TRIAL: True,
        const.CONF_FAN_TRIAL: True,
        const.CONF_COMBINED_TRIAL: True,
        const.CONF_SWING_TRIAL: True,
        const.CONF_MODE_TRIAL: True,
        const.CONF_EXPANDED_MODE_TRIAL: True,
    }
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    assert result["errors"] == {"base": "expanded_mode_requires_non_heat_temperature_trial"}
    controls[const.CONF_NON_HEAT_TEMPERATURE_TRIAL] = True
    result = await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()

    async def call(service, **data):
        return await hass.services.async_call(
            CLIMATE_DOMAIN, service, {"entity_id": eid, **data}, blocking=True
        )

    modes = {"off", "heat", "cool", "dry", "auto"}
    assert set(hass.states.get(eid).attributes["hvac_modes"]) == modes
    for mode in ("cool", "dry", "auto", "heat"):
        await call("set_hvac_mode", hvac_mode=mode)
        state = hass.states.get(eid)
        assert state.state == mode
        assert state.attributes["reported_target_temperature_c"] == 23
        assert set(state.attributes["hvac_modes"]) == modes
        assert state.attributes["fan_control_available"] == (mode != "auto")
        assert state.attributes["swing_control_available"] == (mode != "auto")
        assert state.attributes["temperature_control_available"] == (mode != "auto")
        if mode != "auto":
            await call("set_fan_mode", fan_mode="high")
            await call("set_swing_mode", swing_mode="horizontal")
            await call("set_temperature", temperature=25)
            state = hass.states.get(eid)
            assert state.attributes["temperature"] == 25
            assert state.attributes["fan_mode"] == "high"
            assert state.attributes["swing_mode"] == "horizontal"
            await call("set_temperature", temperature=23)
            await call("set_fan_mode", fan_mode="medium")
            await call("set_swing_mode", swing_mode="both")
        await call("turn_off")
        assert hass.states.get(eid).state == "off"
        assert set(hass.states.get(eid).attributes["hvac_modes"]) == modes
        with pytest.raises(HomeAssistantError):
            await call("set_temperature", temperature=25)
    controls[const.CONF_EXPANDED_MODE_TRIAL] = False
    await reconfigure(hass, entry, DATA[CONF_HOST], **controls)
    await hass.async_block_till_done()
    assert set(hass.states.get(eid).attributes["hvac_modes"]) == {"off", "heat"}
    assert entity_id(hass, entry) == eid
