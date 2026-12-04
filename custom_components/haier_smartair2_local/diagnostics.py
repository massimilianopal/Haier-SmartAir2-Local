"""Allowlisted diagnostic counters; no device identity or private settings."""

from typing import Any

from homeassistant.core import HomeAssistant

from .const import (
    CONF_POWER_TRIAL,
    CONF_FAN_TRIAL,
    CONF_COMBINED_TRIAL,
    CONF_SWING_TRIAL,
    CONF_MODE_TRIAL,
    CONF_NON_HEAT_TEMPERATURE_TRIAL,
    CONF_EXPANDED_MODE_TRIAL,
    CONF_TEMPERATURE_TRIAL,
    REFERENCE_PROFILE,
    SIMULATOR_ONLY,
    VERSION,
)
from .coordinator import HaierConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: HaierConfigEntry
) -> dict[str, Any]:
    """Never include config entry data, device name, raw frames or address."""
    runtime = getattr(config_entry, "runtime_data", None)
    return {
        "integration_version": VERSION,
        "profile": REFERENCE_PROFILE,
        "simulator_only": SIMULATOR_ONLY,
        "read_only": config_entry.data.get(CONF_POWER_TRIAL) is not True,
        "build_stage": "hardware_expanded_mode_trial",
        "temperature_trial": config_entry.data.get(CONF_TEMPERATURE_TRIAL) is True,
        "fan_trial": config_entry.data.get(CONF_FAN_TRIAL) is True,
        "combined_controls_trial": config_entry.data.get(CONF_COMBINED_TRIAL) is True,
        "swing_trial": config_entry.data.get(CONF_SWING_TRIAL) is True,
        "mode_trial": config_entry.data.get(CONF_MODE_TRIAL) is True,
        "non_heat_temperature_trial": config_entry.data.get(CONF_NON_HEAT_TEMPERATURE_TRIAL)
        is True,
        "expanded_mode_trial": config_entry.data.get(CONF_EXPANDED_MODE_TRIAL) is True,
        "session": runtime.client.diagnostics() if runtime is not None else {"phase": "not_loaded"},
    }
