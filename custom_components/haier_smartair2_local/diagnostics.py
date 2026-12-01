"""Allowlisted diagnostic counters; no device identity or private settings."""

from typing import Any

from homeassistant.core import HomeAssistant

from .const import REFERENCE_PROFILE, SIMULATOR_ONLY, VERSION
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
        "read_only": True,
        "build_stage": "hardware_readonly_trial",
        "session": runtime.client.diagnostics() if runtime is not None else {"phase": "not_loaded"},
    }
