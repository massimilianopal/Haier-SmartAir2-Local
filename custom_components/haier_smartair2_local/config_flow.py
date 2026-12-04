"""Reference-profile configuration and explicit control permission."""

from collections.abc import Mapping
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
            probatio.Optional(const.CONF_ENABLE_CONTROLS, default=False): bool,
        }
    )


def _control_permissions(user_input: dict[str, Any]) -> dict[str, bool]:
    """Explicit consent only; preserve legacy storage and protocol guard semantics."""
    enabled = user_input.get(const.CONF_ENABLE_CONTROLS) is True
    return dict.fromkeys(const.CONTROL_TRIAL_KEYS, enabled)


def _reconfigure_data(endpoint: Endpoint, previous: Mapping[str, Any]) -> dict[str, str | bool]:
    """Explicitly clear formerly enabled keys when HA merges entry data."""
    data = endpoint.data()
    for key in (*const.CONTROL_TRIAL_KEYS, const.CONF_LAN_CONFIRMED):
        if key in previous:
            data[key] = data.get(key, False)
    return data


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
                        **_control_permissions(user_input),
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
        """Change the address or explicitly enable or disable all supported controls."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                endpoint = Endpoint.from_data(
                    {
                        **entry.data,
                        CONF_HOST: user_input[CONF_HOST],
                        const.CONF_LAN_CONFIRMED: user_input.get(const.CONF_LAN_CONFIRMED, False),
                        **_control_permissions(user_input),
                    }
                )
                check_legacy_disabled(self.hass, endpoint)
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
                        return self.async_update_reload_and_abort(
                            entry,
                            data=_reconfigure_data(endpoint, entry.data),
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
                        result = self.async_update_reload_and_abort(
                            entry, data=_reconfigure_data(endpoint, entry.data)
                        )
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
                        probatio.Optional(const.CONF_ENABLE_CONTROLS, default=False): bool,
                    }
                ),
                user_input
                if user_input is not None
                else {
                    **entry.data,
                    const.CONF_ENABLE_CONTROLS: all(
                        entry.data.get(key) is True for key in const.CONTROL_TRIAL_KEYS
                    ),
                },
            ),
            errors=errors,
        )
