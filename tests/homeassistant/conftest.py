"""HA fixture setup dedicated to synthetic loopback traffic."""

from pathlib import Path

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.const import CONF_HOST, CONF_MAC

from custom_components.haier_smartair2_local import const
from custom_components.haier_smartair2_local.protocol import Client, Timing
from tests.simulator import Simulator
from tests.synthetic import IDENTITY

TEST_DATA = {
    CONF_HOST: "127.0.0.1",
    CONF_MAC: IDENTITY,
    const.CONF_PROFILE: const.REFERENCE_PROFILE,
}
TEST_NAME = "Synthetic climate"


@pytest.fixture
def hass_config_dir(tmp_path: Path) -> str:
    """Load this repository's integration from an isolated configuration."""
    (tmp_path / "custom_components").symlink_to(
        Path(__file__).resolve().parents[2] / "custom_components",
        target_is_directory=True,
    )
    return str(tmp_path)


@pytest.fixture
async def simulator(hass: HomeAssistant, monkeypatch, socket_enabled):
    """Use a real simulator and shorter test-only connection timings."""
    sim = Simulator()
    port = await sim.start()
    monkeypatch.setattr(const, "PORT", port)
    monkeypatch.setattr(const, "PROBE_TIMEOUT", 0.4)
    cfg = Timing(
        connect_timeout=0.15,
        response_timeout=0.15,
        min_gap=0.005,
        heartbeat=0.6,
        stale_after=1.5,
        backoff_min=0.02,
        backoff_max=0.05,
    )
    from custom_components.haier_smartair2_local import connection

    def factory(endpoint):
        checked = connection.Endpoint.from_data(endpoint.data())
        return Client(
            checked.host,
            checked.identity,
            port=port,
            timing=cfg,
            allow_power_commands=checked.power_trial_confirmed,
            hardware_power_trial=checked.power_trial_confirmed,
            allow_temperature_trial=checked.temperature_trial_confirmed,
            allow_fan_trial=checked.fan_trial_confirmed,
            allow_combined_trial=checked.combined_trial_confirmed,
            allow_swing_trial=checked.swing_trial_confirmed,
            allow_mode_trial=checked.mode_trial_confirmed,
            allow_non_heat_temperature_trial=checked.non_heat_temperature_trial_confirmed,
            allow_expanded_mode_trial=checked.expanded_mode_trial_confirmed,
        )

    monkeypatch.setattr(connection, "build_client", factory)
    try:
        yield sim
    finally:
        for entry in hass.config_entries.async_entries(const.DOMAIN):
            if entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY):
                await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        await sim.stop()
