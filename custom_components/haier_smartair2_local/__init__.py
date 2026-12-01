"""Home Assistant adapter; the protocol subpackage imports without HA."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import HaierConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: HaierConfigEntry) -> None:
    """Synchronize one read-only session before forwarding climate setup."""
    # Lazy imports preserve the standalone protocol's dependency-free tests.
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
    from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

    from .connection import Endpoint, EndpointBusy, InvalidConfiguration, build_client, reserve
    from .const import DOMAIN
    from .coordinator import HaierCoordinator
    from .protocol import SessionError

    try:
        endpoint = Endpoint.from_data(entry.data)
        if entry.unique_id != endpoint.identity:
            raise InvalidConfiguration("invalid_mac")
    except InvalidConfiguration as err:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key=err.key) from None
    try:
        lease = reserve(hass, endpoint)
    except InvalidConfiguration as err:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key=err.key) from None
    except EndpointBusy:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="endpoint_busy"
        ) from None

    coordinator: HaierCoordinator | None = None
    try:
        coordinator = HaierCoordinator(hass, entry, build_client(endpoint), lease)
        await coordinator.async_start()
        entry.runtime_data = coordinator
        entry.async_on_unload(coordinator.async_stop)

        active_coordinator = coordinator

        async def shutdown(_event: object) -> None:
            await active_coordinator.async_stop()

        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown))
        await hass.config_entries.async_forward_entry_setups(entry, [Platform.CLIMATE])
    except BaseException as err:
        if coordinator is not None:
            await coordinator.async_stop()
        else:
            lease.release()
        if isinstance(err, SessionError):
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from None
        raise


async def async_unload_entry(hass: HomeAssistant, entry: HaierConfigEntry) -> None:
    """Unload platforms; HA invokes registered async cleanup afterward."""
    from homeassistant.const import Platform

    await hass.config_entries.async_unload_platforms_or_raise(entry, [Platform.CLIMATE])
