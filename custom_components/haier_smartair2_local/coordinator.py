"""Push-only bridge between the protocol supervisor and Home Assistant."""

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import const
from .connection import Lease
from .protocol import Client, Snapshot

_LOGGER = logging.getLogger(__name__)


class HaierCoordinator(DataUpdateCoordinator[Snapshot]):
    """Reflect confirmed session snapshots without HA starting another poll."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: Client, lease: Lease
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=const.DEFAULT_NAME,
            update_interval=None,
            always_update=False,
        )
        self.client = client
        self._lease = lease
        self._unsubscribe = client.subscribe(self._on_snapshot)
        self._closed = False
        self._stop_lock = asyncio.Lock()

    @callback
    def _on_snapshot(self, snapshot: Snapshot) -> None:
        if not self._closed:
            self.async_set_updated_data(snapshot)

    async def async_start(self) -> None:
        await self.client.start()
        snapshot = await self.client.wait_ready(const.PROBE_TIMEOUT)
        # Initial callback usually arrived already; seed even if it did not.
        if self.data != snapshot:
            self.async_set_updated_data(snapshot)

    async def _async_update_data(self) -> Snapshot:
        # Even manual HA refresh reads the cache; only the supervisor queries.
        return self.client.snapshot

    async def async_stop(self) -> None:
        async with self._stop_lock:
            if self._closed:
                return
            self._closed = True
            self._unsubscribe()
            try:
                await self.client.stop()
            finally:
                self._lease.release()


HaierConfigEntry = ConfigEntry[HaierCoordinator]
