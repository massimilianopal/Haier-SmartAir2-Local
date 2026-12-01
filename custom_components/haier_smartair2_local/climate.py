"""Read-only representation of confirmed reference-profile climate state."""

from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import CONF_MAC, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, REFERENCE_MODEL
from .coordinator import HaierConfigEntry, HaierCoordinator
from .protocol import DeviceState, Mode

# SMART semantics are unresolved; do not make up an HA AUTO mapping.
_REPORTED_MODES = {
    Mode.HEAT: HVACMode.HEAT,
    Mode.COOL: HVACMode.COOL,
    Mode.DRY: HVACMode.DRY,
    Mode.FAN: HVACMode.FAN_ONLY,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HaierConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([HaierClimate(entry)])


class HaierClimate(CoordinatorEntity[HaierCoordinator], ClimateEntity):
    """Display confirmed state only; no writable feature claims."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature(0)

    def __init__(self, entry: HaierConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        identity = entry.data[CONF_MAC]
        self._attr_unique_id = f"{identity}_climate"
        # Domain-scoped ID avoids automatically merging with the old
        # integration's registry device during later migration.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identity)},
            manufacturer="Haier",
            model=REFERENCE_MODEL,
            name=entry.title,
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.available

    @property
    def _reported(self) -> DeviceState | None:
        return self.coordinator.data.state if self.available else None

    @property
    def hvac_mode(self) -> HVACMode | None:
        state = self._reported
        if state is None:
            return None
        if not state.power:
            return HVACMode.OFF
        return _REPORTED_MODES.get(state.mode) if state.mode is not None else None

    @property
    def hvac_modes(self) -> list[HVACMode]:
        # HA has no dedicated read-only climate flag. Advertise only the
        # currently reported mode and explicitly reject every setter.
        current = self.hvac_mode
        return [current] if current is not None else []

    @property
    def native_current_temperature(self) -> float | None:
        state = self._reported
        return state.ambient_temperature if state else None

    @property
    def native_target_temperature(self) -> float | None:
        state = self._reported
        return state.target_temperature if state else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._reported
        if state is None:
            return {"read_only": True}
        # Native HA target/fan/swing attributes require write capability bits.
        # Report them separately without pretending that those controls work.
        return {
            "read_only": True,
            "reported_target_temperature_c": state.target_temperature,
            "reported_mode": state.mode.name.lower() if state.mode is not None else None,
            "reported_fan": state.fan.name.lower() if state.fan is not None else None,
            "reported_vertical_oscillation": state.vertical_oscillation,
            "reported_horizontal_oscillation": state.horizontal_oscillation,
        }

    @staticmethod
    def _reject() -> None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="read_only"
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        self._reject()

    async def async_turn_on(self) -> None:
        self._reject()

    async def async_turn_off(self) -> None:
        self._reject()

    async def async_toggle(self) -> None:
        self._reject()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        self._reject()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        self._reject()

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        self._reject()

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        self._reject()
