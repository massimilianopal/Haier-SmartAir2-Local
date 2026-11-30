# Architecture and 0.1.0 scope

**Status: proposal — awaiting explicit design approval.** This document does not authorize implementation or changes to a live Home Assistant instance.

## Goals and boundaries

The design targets the plaintext word-based SmartAir2 dialect, not every device using the SmartAir2 app. Reliability takes priority over advanced capability coverage. Reject unrecognized frame formats rather than guessing. See [protocol evidence](protocol.md) and [compatibility](compatibility.md).

The initial climate entity should expose power, ambient and target temperatures, heat/cool, validated fan speeds and vertical swing. Sync changes made with the original IR remote. AUTO/SMART, dry and fan-only require explicit hardware and HA semantic validation. Optional sensors and presets are out of the initial scope.

## Proposed component layout

All runtime files will live under one HACS component directory. The protocol client must remain importable and testable without Home Assistant or Node.js.

```
custom_components/haier_smartair2_local/
    __init__.py
    manifest.json
    config_flow.py
    const.py
    coordinator.py
    climate.py
    diagnostics.py
    strings.json
    translations/en.json
    translations/it.json
    protocol/
        __init__.py
        framing.py
        codec.py
        models.py
        client.py
        errors.py
tests/
    unit/
    integration/
    homeassistant/
    fixtures/
docs/
```

This is a design target, not a claim that these files exist. Keep the library internal initially rather than separately packaging/hosting it. A PyPI package can be considered once its API is stable.

## Session lifecycle

```
STOPPED -> CONNECTING -> SYNCING -> READY
               |            |        |
               +------------+--------+--> DISCONNECTED / BACKOFF
                                               |
                                               +--> CONNECTING
Any state -> STOPPING -> STOPPED
```

One supervisor owns the connection and reconnection for each device. One reader handles incoming bytes. Session generations isolate stale responses; reconnect clears pending requests, RX buffers and confirmed-state freshness. Enter READY only after a valid non-mutating status query and recognition of the supported device dialect.

EOF, RST and unrecoverable transport errors invalidate availability immediately. A slow response alone is not a proven TCP failure: a bounded freshness policy and safe queries detect long-lived silent sockets. Reconnection must close the old stream, wait for cleanup and delay retries with capped exponential backoff and jitter; reset backoff only after successful protocol sync. No retry loops without a real wait.

Every lifecycle transition, including failed partial setup, cancellation, unload or shutdown during connect and backoff, must leave no orphaned task, callback, timer, future or socket. Stop is idempotent.

## Commands and state

- Single in-flight transaction per device; bounded queue or transaction lock, explicit deadline, pacing per telegram, sequence correlation within the current session.
- Separate requested from confirmed state. Decode valid responses into immutable snapshots; do not publish fabricated default temperatures, power state or ACK success.
- Require fresh state for dependent read-modify-write operations. Preserve verified writable fields not being changed; do not blindly echo sensor values or unknown reserved bits.
- Correlate command response by session, direction, type/subcommand, device identity and sequence where confirmed by hardware. Verify resulting state; a matching sequence alone is not proof the appliance applied a command.
- Explicit on or a non-off HVAC mode may turn the unit on. Temperature, fan and swing changes while off must not automatically power on; if safe off-state editing is unsupported, report a clear error rather than silently staging/replaying a change.
- When a write outcome is uncertain, perform a read-only sync. Never automatically repeat a state-mutating command after disconnection. Pending user jobs must settle (success/error/cancel) and must not become delayed commands after recovery.
- Use a single freshness/heartbeat policy. Prefer unsolicited valid state when available; avoid duplicate polling in HA and the protocol client.

Provisional timings for evaluation, not verified protocol requirements: 5 s connect timeout, 3 s response deadline, minimum 150 ms gap, probe approximately every 15 s when silent, stale after approximately 45 s or repeated probe failure, capped reconnect delay up to 30 s including jitter. Use monotonic time for elapsed duration; tune with hardware evidence.

## Home Assistant adapter

Use config entries with typed runtime data and stable MAC-backed identifiers, device registry and per-device coordinator. UI setup must validate an actual read-only status response; update IP with reconfigure while ensuring the same identity and preventing duplicate entries. Use current native temperature properties (`native_current_temperature`, `native_target_temperature`, `_attr_native_temperature_unit`); choose minimum supported Core after confirming target HA version.

Use a push coordinator with no duplicated polling if unsolicited state is established; otherwise select the appropriate local polling classification. All entity state properties are non-blocking. Explicitly set unavailable on stale/lost communication. Capability flags must depend on validated profile, not generic Haier assumptions. No compressor-action inference from HVAC mode alone.

Diagnostics: connection state, last valid communication, state age, reconnect/timeout/error counters, sanitized cause and integration/protocol version. Redact MAC, local IP, hostnames, device names and any raw frames; logs must be rate-limited and safe for sharing. EN/IT config flow, reconfigure, errors and entity names.

## Decisions required

1. Confirm the initial word-based protocol scope and the internal Python library.
2. Confirm no implicit power-on for temperature/fan/swing and no replay of mutating commands.
3. Confirm advanced features are conditional/deferred; reliability gates are mandatory.
4. Validate supported HA Core, hardware profile, protocol fields and license obligations, and agree hardware test/rollback procedure.

[Phase 0 report](research/phase-0-it.md) contains detailed evidence. Official HA reference: [climate](https://contributors.home-assistant.io/core/entities/climate/), [config flow](https://contributors.home-assistant.io/core/integrations/config-flow/), [data fetching](https://contributors.home-assistant.io/core/integrations/fetching-data/), [diagnostics](https://contributors.home-assistant.io/core/integrations/diagnostics/). [HACS publishing requirements](https://www.hacs.xyz/docs/publish/integration/).
