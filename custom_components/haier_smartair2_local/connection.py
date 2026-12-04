"""Reference-profile endpoint validation and exclusive connection ownership."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from ipaddress import IPv4Address, IPv4Network
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME
from homeassistant.core import HomeAssistant, callback

from . import const
from .protocol import Client, IdentityError, NotReady, SessionError
from .protocol.framing import normalize_identity

_LAN_NETWORKS = tuple(
    IPv4Network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


class InvalidConfiguration(Exception):
    """Config validation failure carrying only a translation key."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class EndpointBusy(SessionError):
    """Another connection owns this endpoint or identity."""


@dataclass(frozen=True, slots=True, repr=False)
class Endpoint:
    """Validated endpoint; never serialize it into shared diagnostics."""

    host: str
    identity: str
    lan_confirmed: bool = False
    power_trial_confirmed: bool = False
    temperature_trial_confirmed: bool = False
    fan_trial_confirmed: bool = False
    combined_trial_confirmed: bool = False
    swing_trial_confirmed: bool = False
    mode_trial_confirmed: bool = False
    non_heat_temperature_trial_confirmed: bool = False
    expanded_mode_trial_confirmed: bool = False

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> "Endpoint":
        if data.get(const.CONF_PROFILE) != const.REFERENCE_PROFILE:
            raise InvalidConfiguration("invalid_profile")
        try:
            address = IPv4Address(str(data.get(CONF_HOST, "")).strip())
        except ValueError:
            raise InvalidConfiguration("invalid_host") from None
        if not address.is_loopback and not any(address in network for network in _LAN_NETWORKS):
            raise InvalidConfiguration("invalid_host")
        if const.SIMULATOR_ONLY and not address.is_loopback:
            raise InvalidConfiguration("hardware_validation_pending")
        lan = not address.is_loopback
        if lan and (
            data.get(const.CONF_LAN_CONFIRMED) is not True
            or any(address in (n.network_address, n.broadcast_address) for n in _LAN_NETWORKS)
        ):
            raise InvalidConfiguration("hardware_validation_pending")
        try:
            identity = normalize_identity(data.get(CONF_MAC, ""))
        except IdentityError:
            raise InvalidConfiguration("invalid_mac") from None
        if identity in {"000000000000", "FFFFFFFFFFFF"}:
            raise InvalidConfiguration("invalid_mac")
        # A multicast address cannot identify an individual Wi-Fi module.
        if int(identity[:2], 16) & 1:
            raise InvalidConfiguration("invalid_mac")
        power = data.get(const.CONF_POWER_TRIAL) is True
        temperature = data.get(const.CONF_TEMPERATURE_TRIAL) is True
        if temperature and not power:
            raise InvalidConfiguration("temperature_requires_power_trial")
        fan = data.get(const.CONF_FAN_TRIAL) is True
        if fan and not temperature:
            raise InvalidConfiguration("fan_requires_temperature_trial")
        combined = data.get(const.CONF_COMBINED_TRIAL) is True
        if combined and not fan:
            raise InvalidConfiguration("combined_requires_fan_trial")
        swing = data.get(const.CONF_SWING_TRIAL) is True
        if swing and not combined:
            raise InvalidConfiguration("swing_requires_combined_trial")
        mode = data.get(const.CONF_MODE_TRIAL) is True
        if mode and not swing:
            raise InvalidConfiguration("mode_requires_swing_trial")
        non_heat_temperature = data.get(const.CONF_NON_HEAT_TEMPERATURE_TRIAL) is True
        if non_heat_temperature and not mode:
            raise InvalidConfiguration("non_heat_temperature_requires_mode_trial")
        expanded_mode = data.get(const.CONF_EXPANDED_MODE_TRIAL) is True
        if expanded_mode and not non_heat_temperature:
            raise InvalidConfiguration("expanded_mode_requires_non_heat_temperature_trial")
        return cls(
            str(address),
            identity,
            lan,
            power,
            temperature,
            fan,
            combined,
            swing,
            mode,
            non_heat_temperature,
            expanded_mode,
        )

    def data(self) -> dict[str, str | bool]:
        data: dict[str, str | bool] = {
            CONF_HOST: self.host,
            CONF_MAC: self.identity,
            const.CONF_PROFILE: const.REFERENCE_PROFILE,
        }
        if self.lan_confirmed:
            data[const.CONF_LAN_CONFIRMED] = True
        if self.power_trial_confirmed:
            data[const.CONF_POWER_TRIAL] = True
        if self.temperature_trial_confirmed:
            data[const.CONF_TEMPERATURE_TRIAL] = True
        if self.fan_trial_confirmed:
            data[const.CONF_FAN_TRIAL] = True
        if self.combined_trial_confirmed:
            data[const.CONF_COMBINED_TRIAL] = True
        if self.swing_trial_confirmed:
            data[const.CONF_SWING_TRIAL] = True
        if self.mode_trial_confirmed:
            data[const.CONF_MODE_TRIAL] = True
        if self.non_heat_temperature_trial_confirmed:
            data[const.CONF_NON_HEAT_TEMPERATURE_TRIAL] = True
        if self.expanded_mode_trial_confirmed:
            data[const.CONF_EXPANDED_MODE_TRIAL] = True
        return data


@callback
def check_legacy_disabled(hass: HomeAssistant, endpoint: Endpoint) -> None:
    """Fail closed until the old integration is disabled and unloaded."""
    if IPv4Address(endpoint.host).is_loopback:
        return
    if any(
        entry.disabled_by is None or entry.state is not ConfigEntryState.NOT_LOADED
        for entry in hass.config_entries.async_entries(const.LEGACY_DOMAIN)
    ):
        raise InvalidConfiguration("legacy_integration_active")


@dataclass(slots=True, repr=False)
class Lease:
    """Exclusive in-process reservation for host AND normalized MAC."""

    keys: tuple[tuple[str, str], tuple[str, str]]
    registry: set[tuple[str, str]]
    released: bool = False

    @callback
    def release(self) -> None:
        if not self.released:
            self.registry.difference_update(self.keys)
            self.released = True


@callback
def reserve(hass: HomeAssistant, endpoint: Endpoint) -> Lease:
    check_legacy_disabled(hass, endpoint)
    # Shared reservations only; all per-entry runtime state uses runtime_data.
    registry: set[tuple[str, str]] = hass.data.setdefault(const.DOMAIN, set())
    keys = (("host", endpoint.host), ("mac", endpoint.identity))
    if any(key in registry for key in keys):
        raise EndpointBusy("Endpoint is already in use")
    registry.update(keys)
    return Lease(keys, registry)


def build_client(endpoint: Endpoint) -> Client:
    """Central factory: only explicitly confirmed dedicated power commands."""
    # Defend in depth even if a caller constructs Endpoint directly.
    checked = Endpoint.from_data(endpoint.data())
    if checked.power_trial_confirmed:
        return Client(
            checked.host,
            checked.identity,
            port=const.PORT,
            allow_power_commands=True,
            hardware_power_trial=True,
            allow_temperature_trial=checked.temperature_trial_confirmed,
            allow_fan_trial=checked.fan_trial_confirmed,
            allow_combined_trial=checked.combined_trial_confirmed,
            allow_swing_trial=checked.swing_trial_confirmed,
            allow_mode_trial=checked.mode_trial_confirmed,
            allow_non_heat_temperature_trial=checked.non_heat_temperature_trial_confirmed,
            allow_expanded_mode_trial=checked.expanded_mode_trial_confirmed,
        )
    return Client(checked.host, checked.identity, port=const.PORT, allow_power_commands=False)


async def probe(hass: HomeAssistant, endpoint: Endpoint) -> None:
    """Require a validated status exchange; close before normal setup."""
    lease = reserve(hass, endpoint)
    client: Client | None = None
    try:
        client = build_client(
            replace(
                endpoint,
                power_trial_confirmed=False,
                temperature_trial_confirmed=False,
                fan_trial_confirmed=False,
                combined_trial_confirmed=False,
                swing_trial_confirmed=False,
                mode_trial_confirmed=False,
                non_heat_temperature_trial_confirmed=False,
                expanded_mode_trial_confirmed=False,
            )
        )
        await client.start()
        snapshot = await client.wait_ready(const.PROBE_TIMEOUT)
        if not snapshot.available or snapshot.state is None:
            raise NotReady("No validated status")
    finally:
        try:
            if client is not None:
                await client.stop()
        finally:
            lease.release()


def entry_title(data: Mapping[str, Any]) -> str:
    """Use a user label or neutral name, never an address or MAC by default."""
    name = str(data.get(CONF_NAME, "")).strip()
    return name[:80] or const.DEFAULT_NAME
