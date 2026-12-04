"""Explicit reference profile, read-only validation and safe reconfiguration."""

from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME
from homeassistant.exceptions import HomeAssistantError

from . import const
from .connection import (
    Endpoint,
    EndpointBusy,
    InvalidConfiguration,
    check_legacy_disabled,
    entry_title,
    probe,
)
from .protocol import SessionError


def _user_schema() -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Required(CONF_HOST): str,
            probatio.Required(CONF_MAC): str,
            probatio.Required(const.CONF_PROFILE): probatio.In(
                {const.REFERENCE_PROFILE: const.REFERENCE_MODEL}
            ),
            probatio.Optional(CONF_NAME, default=const.DEFAULT_NAME): str,
            probatio.Optional(const.CONF_LAN_CONFIRMED, default=False): bool,
        }
    )


class HaierConfigFlow(ConfigFlow, domain=const.DOMAIN):
    """Only configure explicitly selected ordinary-profile modules."""

    VERSION = 1

    def _host_in_use(self, host: str, *, exclude: str | None = None) -> bool:
        return any(
            other.entry_id != exclude and other.data.get(CONF_HOST) == host
            for other in self.hass.config_entries.async_entries(const.DOMAIN)
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                endpoint = Endpoint.from_data(
                    {
                        **user_input,
                        const.CONF_POWER_TRIAL: False,
                        const.CONF_TEMPERATURE_TRIAL: False,
                        const.CONF_FAN_TRIAL: False,
                        const.CONF_COMBINED_TRIAL: False,
                        const.CONF_SWING_TRIAL: False,
                        const.CONF_MODE_TRIAL: False,
                        const.CONF_NON_HEAT_TEMPERATURE_TRIAL: False,
                        const.CONF_EXPANDED_MODE_TRIAL: False,
                    }
                )
                check_legacy_disabled(self.hass, endpoint)
            except InvalidConfiguration as err:
                errors["base"] = err.key
            else:
                await self.async_set_unique_id(endpoint.identity)
                self._abort_if_unique_id_configured()
                if self._host_in_use(endpoint.host):
                    return self.async_abort(reason="endpoint_configured")
                try:
                    await probe(self.hass, endpoint)
                except InvalidConfiguration as err:
                    errors["base"] = err.key
                except EndpointBusy:
                    errors["base"] = "endpoint_busy"
                except SessionError:
                    errors["base"] = "cannot_connect"
                else:
                    # Check again: another flow could have finished during probe.
                    self._abort_if_unique_id_configured()
                    if self._host_in_use(endpoint.host):
                        return self.async_abort(reason="endpoint_configured")
                    return self.async_create_entry(
                        title=entry_title(user_input), data=endpoint.data()
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_user_schema(), user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or explicitly opt in to the dedicated power trial."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                endpoint = Endpoint.from_data(
                    {
                        **entry.data,
                        CONF_HOST: user_input[CONF_HOST],
                        const.CONF_LAN_CONFIRMED: user_input.get(const.CONF_LAN_CONFIRMED, False),
                        const.CONF_POWER_TRIAL: user_input.get(const.CONF_POWER_TRIAL, False),
                        const.CONF_FAN_TRIAL: user_input.get(const.CONF_FAN_TRIAL, False),
                        const.CONF_SWING_TRIAL: user_input.get(const.CONF_SWING_TRIAL, False),
                        const.CONF_MODE_TRIAL: user_input.get(const.CONF_MODE_TRIAL, False),
                        const.CONF_NON_HEAT_TEMPERATURE_TRIAL: user_input.get(
                            const.CONF_NON_HEAT_TEMPERATURE_TRIAL, False
                        ),
                        const.CONF_EXPANDED_MODE_TRIAL: user_input.get(
                            const.CONF_EXPANDED_MODE_TRIAL, False
                        ),
                        const.CONF_COMBINED_TRIAL: user_input.get(const.CONF_COMBINED_TRIAL, False),
                        const.CONF_TEMPERATURE_TRIAL: user_input.get(
                            const.CONF_TEMPERATURE_TRIAL, False
                        ),
                    }
                )
                check_legacy_disabled(self.hass, endpoint)
                if endpoint.power_trial_confirmed and (
                    entry.state is not ConfigEntryState.LOADED
                    or endpoint.host != entry.data.get(CONF_HOST)
                ):
                    raise InvalidConfiguration("power_trial_existing_session")
                if entry.unique_id != endpoint.identity:
                    raise InvalidConfiguration("invalid_mac")
            except InvalidConfiguration as err:
                errors["base"] = err.key
            else:
                await self.async_set_unique_id(endpoint.identity)
                if self._host_in_use(endpoint.host, exclude=entry.entry_id):
                    return self.async_abort(reason="endpoint_configured")
                if entry.state is ConfigEntryState.LOADED and (
                    endpoint.host == entry.data.get(CONF_HOST)
                ):
                    if entry.runtime_data.client.snapshot.available:
                        data = endpoint.data()
                        if const.CONF_POWER_TRIAL in entry.data:
                            data[const.CONF_POWER_TRIAL] = endpoint.power_trial_confirmed
                        if const.CONF_TEMPERATURE_TRIAL in entry.data:
                            data[const.CONF_TEMPERATURE_TRIAL] = (
                                endpoint.temperature_trial_confirmed
                            )
                        if const.CONF_FAN_TRIAL in entry.data:
                            data[const.CONF_FAN_TRIAL] = endpoint.fan_trial_confirmed
                        if const.CONF_COMBINED_TRIAL in entry.data:
                            data[const.CONF_COMBINED_TRIAL] = endpoint.combined_trial_confirmed
                        if const.CONF_SWING_TRIAL in entry.data:
                            data[const.CONF_SWING_TRIAL] = endpoint.swing_trial_confirmed
                        if const.CONF_MODE_TRIAL in entry.data:
                            data[const.CONF_MODE_TRIAL] = endpoint.mode_trial_confirmed
                        if const.CONF_NON_HEAT_TEMPERATURE_TRIAL in entry.data:
                            data[const.CONF_NON_HEAT_TEMPERATURE_TRIAL] = (
                                endpoint.non_heat_temperature_trial_confirmed
                            )
                        if const.CONF_EXPANDED_MODE_TRIAL in entry.data:
                            data[const.CONF_EXPANDED_MODE_TRIAL] = (
                                endpoint.expanded_mode_trial_confirmed
                            )
                        return self.async_update_reload_and_abort(
                            entry,
                            data=data,
                            reload_even_if_entry_is_unchanged=False,
                        )
                    errors["base"] = "cannot_connect"
                elif entry.state.recoverable:
                    # A different IP might be the same module. Release the old
                    # session before opening a probe; restore it on failure.
                    restore = entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY)
                    unloaded = False
                    committed = False
                    try:
                        if restore:
                            if not await self.hass.config_entries.async_unload(entry.entry_id):
                                raise EndpointBusy("Existing session could not be unloaded")
                            unloaded = True
                        await probe(self.hass, endpoint)
                        if self._host_in_use(endpoint.host, exclude=entry.entry_id):
                            return self.async_abort(reason="endpoint_configured")
                        result = self.async_update_reload_and_abort(entry, data=endpoint.data())
                        committed = True
                        return result
                    except InvalidConfiguration as err:
                        errors["base"] = err.key
                    except EndpointBusy:
                        errors["base"] = "endpoint_busy"
                    except SessionError:
                        errors["base"] = "cannot_connect"
                    except HomeAssistantError:
                        errors["base"] = "endpoint_busy"
                    finally:
                        if unloaded and not committed:
                            self.hass.config_entries.async_schedule_reload(entry.entry_id)
                else:
                    errors["base"] = "endpoint_busy"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(
                    {
                        probatio.Required(CONF_HOST): str,
                        probatio.Optional(const.CONF_LAN_CONFIRMED, default=False): bool,
                        probatio.Optional(const.CONF_POWER_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_TEMPERATURE_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_FAN_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_COMBINED_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_SWING_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_MODE_TRIAL, default=False): bool,
                        probatio.Optional(const.CONF_EXPANDED_MODE_TRIAL, default=False): bool,
                        probatio.Optional(
                            const.CONF_NON_HEAT_TEMPERATURE_TRIAL, default=False
                        ): bool,
                    }
                ),
                user_input or entry.data,
            ),
            errors=errors,
        )
