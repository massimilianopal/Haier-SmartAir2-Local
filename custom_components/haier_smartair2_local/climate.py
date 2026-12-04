"""Confirmed climate state with opt-in power and fixed-profile temperature trials."""

from typing import Any, NoReturn

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.const import CONF_MAC, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .connection import Endpoint, InvalidConfiguration, check_legacy_disabled
from .const import DOMAIN, REFERENCE_MODEL
from .coordinator import HaierConfigEntry, HaierCoordinator
from .protocol import DeviceState, Fan, Mode, SessionError, UnsupportedCommand
from .protocol.models import (
    MODE_TRIAL_MODES,
    TEMPERATURE_MAX_C,
    TEMPERATURE_MIN_C,
    TEMPERATURE_RANGE_C,
)

# SMART was confirmed by the reference IR observation and manufacturer manual.
_FAN_MODES = {fan.name.lower(): fan for fan in Fan}
_SWING_MODES = {"off": 0, "vertical": 1, "horizontal": 2, "both": 3}
_SWING_NAMES = {word: name for name, word in _SWING_MODES.items()}
_REPORTED_MODES = {
    Mode.HEAT: HVACMode.HEAT,
    Mode.COOL: HVACMode.COOL,
    Mode.DRY: HVACMode.DRY,
    Mode.FAN: HVACMode.FAN_ONLY,
    Mode.SMART: HVACMode.AUTO,
}

_TRIAL_HVAC_MODES = {_REPORTED_MODES[mode]: mode for mode in MODE_TRIAL_MODES}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HaierConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([HaierClimate(entry)])


class HaierClimate(CoordinatorEntity[HaierCoordinator], ClimateEntity):
    """Advertise only validated, explicitly enabled power controls."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature(0)

    def __init__(self, entry: HaierConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._endpoint = Endpoint.from_data(entry.data)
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
    def _power_enabled(self) -> bool:
        return (
            self._endpoint.power_trial_confirmed
            and self.available
            and self.coordinator.client.power_control_available
        )

    @property
    def _temperature_enabled(self) -> bool:
        return (
            self._endpoint.temperature_trial_confirmed
            and self.available
            and self.coordinator.client.temperature_control_available
        )

    @property
    def _fan_enabled(self) -> bool:
        return (
            self._endpoint.fan_trial_confirmed
            and self.available
            and self.coordinator.client.fan_control_available
        )

    @property
    def fan_modes(self) -> list[str] | None:
        return list(_FAN_MODES) if self._fan_enabled else None

    @property
    def fan_mode(self) -> str | None:
        state = self._reported
        return state.fan.name.lower() if state is not None and state.fan is not None else None

    @property
    def _swing_enabled(self) -> bool:
        return (
            self._endpoint.swing_trial_confirmed
            and self.available
            and self.coordinator.client.swing_control_available
        )

    @property
    def swing_modes(self) -> list[str] | None:
        return list(_SWING_MODES) if self._swing_enabled else None

    @property
    def swing_mode(self) -> str | None:
        state = self._reported
        return _SWING_NAMES.get(state.airflow_word) if state is not None else None

    @property
    def _mode_enabled(self) -> bool:
        return (
            self._endpoint.mode_trial_confirmed
            and self.available
            and self.coordinator.client.mode_control_available
        )

    @property
    def min_temp(self) -> float:
        return (
            float(TEMPERATURE_MIN_C)
            if self._endpoint.temperature_trial_confirmed
            else super().min_temp
        )

    @property
    def max_temp(self) -> float:
        return (
            float(TEMPERATURE_MAX_C)
            if self._endpoint.temperature_trial_confirmed
            else super().max_temp
        )

    @property
    def target_temperature_step(self) -> float:
        return 1.0

    @property
    def supported_features(self) -> ClimateEntityFeature:
        features = ClimateEntityFeature(0)
        if self._power_enabled:
            features |= ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        if self._temperature_enabled:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if self._fan_enabled:
            features |= ClimateEntityFeature.FAN_MODE
        if self._swing_enabled:
            features |= ClimateEntityFeature.SWING_MODE
        return features

    @property
    def hvac_modes(self) -> list[HVACMode]:
        # HA has no dedicated read-only climate flag. Advertise only the
        # currently reported mode and explicitly reject every setter.
        if self._mode_enabled:
            return [
                HVACMode.OFF,
                *(_REPORTED_MODES[mode] for mode in self.coordinator.client.mode_choices),
            ]
        if self._power_enabled:
            state = self._reported
            if state is not None and state.mode is not None and state.mode in _REPORTED_MODES:
                return [HVACMode.OFF, _REPORTED_MODES[state.mode]]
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
            "read_only": not (
                self._power_enabled
                or self._temperature_enabled
                or self._fan_enabled
                or self._swing_enabled
                or self._mode_enabled
            ),
            "power_only_trial": self._endpoint.power_trial_confirmed
            and not self._endpoint.temperature_trial_confirmed,
            "temperature_trial": self._endpoint.temperature_trial_confirmed,
            "temperature_control_available": self._temperature_enabled,
            "fan_trial": self._endpoint.fan_trial_confirmed,
            "combined_controls_trial": self._endpoint.combined_trial_confirmed,
            "swing_trial": self._endpoint.swing_trial_confirmed,
            "mode_trial": self._endpoint.mode_trial_confirmed,
            "non_heat_temperature_trial": self._endpoint.non_heat_temperature_trial_confirmed,
            "expanded_mode_trial": self._endpoint.expanded_mode_trial_confirmed,
            "mode_control_available": self._mode_enabled,
            "swing_control_available": self._swing_enabled,
            "fan_control_available": self._fan_enabled,
            "reported_target_temperature_c": state.target_temperature,
            "reported_mode": state.mode.name.lower() if state.mode is not None else None,
            "reported_fan": state.fan.name.lower() if state.fan is not None else None,
            "reported_vertical_oscillation": state.vertical_oscillation,
            "reported_horizontal_oscillation": state.horizontal_oscillation,
        }

    @staticmethod
    def _reject() -> NoReturn:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="read_only")

    async def _set_power(self, power: bool, *, expected_mode: Mode | None = None) -> None:
        if not self._power_enabled:
            self._reject()
        try:
            check_legacy_disabled(self.hass, self._endpoint)
            await self.coordinator.client.set_power(power, expected_mode=expected_mode)
        except InvalidConfiguration as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key
            ) from None
        except (SessionError, UnsupportedCommand):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="power_trial_failed"
            ) from None

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self._set_power(False)
            return
        desired = _TRIAL_HVAC_MODES.get(hvac_mode)
        state = self._reported
        if desired is None or state is None:
            self._reject()
        if state.mode is desired:
            await self._set_power(True, expected_mode=desired)
            return
        if not self._mode_enabled or desired not in self.coordinator.client.mode_choices:
            self._reject()
        try:
            check_legacy_disabled(self.hass, self._endpoint)
            await self.coordinator.client.set_mode(desired, expected_power=state.power)
        except InvalidConfiguration as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key
            ) from None
        except (SessionError, UnsupportedCommand):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="mode_trial_failed"
            ) from None

    async def async_turn_on(self) -> None:
        await self._set_power(True)

    async def async_turn_off(self) -> None:
        await self._set_power(False)

    async def async_toggle(self) -> None:
        self._reject()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        value = kwargs.get("temperature")
        state = self._reported
        mode = self.hvac_mode
        if (
            not self._temperature_enabled
            or type(value) not in (int, float)
            or value not in TEMPERATURE_RANGE_C
            or state is None
            or state.mode not in (Mode.HEAT, Mode.COOL, Mode.DRY)
            or kwargs.get("hvac_mode", mode) != mode
            # HA forwards service routing metadata together with the value.
            or set(kwargs)
            - {
                "temperature",
                "hvac_mode",
                "entity_id",
                "device_id",
                "area_id",
                "floor_id",
                "label_id",
            }
        ):
            self._reject()
        # The exact-type guard above also excludes bool and fractional values.
        # Narrow the type for the static checker before converting HA's float.
        assert isinstance(value, (int, float))
        try:
            check_legacy_disabled(self.hass, self._endpoint)
            await self.coordinator.client.set_target_temperature(
                int(value), expected_mode=state.mode
            )
        except InvalidConfiguration as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key
            ) from None
        except (SessionError, UnsupportedCommand):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="temperature_trial_failed"
            ) from None

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        state = self._reported
        if (
            not self._fan_enabled
            or fan_mode not in _FAN_MODES
            or state is None
            or state.mode is None
        ):
            self._reject()
        try:
            check_legacy_disabled(self.hass, self._endpoint)
            await self.coordinator.client.set_fan(_FAN_MODES[fan_mode], expected_mode=state.mode)
        except InvalidConfiguration as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key
            ) from None
        except (SessionError, UnsupportedCommand):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="fan_trial_failed"
            ) from None

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        state = self._reported
        if (
            not self._swing_enabled
            or swing_mode not in _SWING_MODES
            or state is None
            or state.mode is None
        ):
            self._reject()
        try:
            check_legacy_disabled(self.hass, self._endpoint)
            await self.coordinator.client.set_swing(
                _SWING_MODES[swing_mode], expected_mode=state.mode
            )
        except InvalidConfiguration as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key
            ) from None
        except (SessionError, UnsupportedCommand):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="swing_trial_failed"
            ) from None

    async def async_set_swing_horizontal_mode(self, swing_horizontal_mode: str) -> None:
        self._reject()
