# Architecture and 0.1.0 scope

> Historical design/test baseline (2026-12-01). For the current release scope, physical results and remaining limitations, see [implementation status](implementation-status.md) and [roadmap](../ROADMAP.md).

**Status: approved design baseline — 2026-11-30 ([#1](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/1)).** Phase 1 design gates accepted on 2026-12-01; offline Phase 2 implementation may begin. The 2026-12-01 [conservative protocol contract](protocol-contract.md) defines the staged read/write boundary, with independent appliance verification tracked in [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5). This approval does not authorize physical-device testing, changes to a live Home Assistant instance or public release.

## Goals and boundaries

The design targets the plaintext word-based SmartAir2 dialect, not every device using the SmartAir2 app. Reliability takes priority over advanced capability coverage. Reject unrecognized frame formats rather than guessing. See [protocol evidence](protocol.md) and [compatibility](compatibility.md).

The approved initial climate scope includes power, ambient and target temperatures, heat/cool, validated fan speeds and vertical swing. Sync changes made with the original IR remote. Separate oscillation from fixed louver orientations: the Nebula remote provides both; vertical oscillation bit 0 and horizontal bit 1 are independently verified for reading, but the tested ordinary HEAT LAN state does not distinguish fixed inclinations. The existing group write has been observed clearing the unrelated horizontal bit during a temperature edit; safe preservation in the new implementation remains pending. Know both bits to avoid unrelated-axis changes. Horizontal write/UI is not yet in the approved initial scope. Do not claim or overwrite unverified orientations; expose only verified capabilities. AUTO/SMART, dry and fan-only require explicit hardware and HA semantic validation. Optional sensors and presets are out of the initial scope.

## Planned component layout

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

- Single in-flight transaction per device, including routine read queries as well as mutations; bounded queue or transaction lock, explicit deadline, pacing per telegram, sequence correlation within the current session. Target observation 06 shows old poll state arriving after a group-write TX; observation 09 shows three outstanding requests (4D02, 4D5F, 4D01) before any response. Avoid both overlap and fixed-delay assumptions.
- Separate requested from confirmed state. Decode valid responses into immutable snapshots; do not publish fabricated default temperatures, power state or ACK success.
- Require fresh state for dependent read-modify-write operations. Preserve verified writable fields not being changed; do not blindly echo sensor values or unknown reserved bits.
- Correlate command response by session, direction, type/subcommand, device identity and sequence where confirmed by hardware. Verify resulting state; a matching sequence alone is not proof the appliance applied a command.
- Explicit on or a non-off HVAC mode may turn the unit on. For the verified ordinary profile, use dedicated power commands and await a matching 02/6D01 status with the desired power postcondition before sending another request. A candidate optimization is to skip a group write when confirmed retained settings already satisfy the explicit request. Observation 09 supports the design but did not isolate ON from its overlapping group write; validate separately. A mode change from OFF and any needed group write require their own verified safety rules; reject the requested mode before powering on if the subsequent change is not safely supported. Normal runtime 4D5F transmission remains disabled until independent per-profile write-mask validation passes #5. Temperature, fan and swing changes while off must not automatically power on; if safe off-state editing is unsupported, report a clear error rather than silently staging/replaying a change.
- When a write outcome is uncertain, perform a read-only sync. Never automatically repeat a state-mutating command after disconnection. Pending user jobs must settle (success/error/cancel) and must not become delayed commands after recovery.
- Use a single freshness/heartbeat policy. Prefer unsolicited valid state when available; avoid duplicate polling in HA and the protocol client.

Provisional timings for evaluation, not verified protocol requirements: 5 s connect timeout, 3 s response deadline, minimum 150 ms gap, probe approximately every 15 s when silent, stale after approximately 45 s or repeated probe failure, capped reconnect delay up to 30 s including jitter. Use monotonic time for elapsed duration; tune with hardware evidence. Observation 07 records successful query delays up to about 1.45 s after OFF, so do not lower provisional response deadlines to the usual subsecond turnaround.

## Home Assistant adapter

Use config entries with typed runtime data and stable MAC-backed identifiers, device registry and per-device coordinator. UI setup must validate an actual read-only status response; update IP with reconfigure while ensuring the same identity and preventing duplicate entries. Use current native temperature properties (`native_current_temperature`, `native_target_temperature`, `_attr_native_temperature_unit`); target Core 2026.11.3 (owner confirmed) and Python 3.14.10 in CI per pinned release; compatibility unverified until adapter tests pass.

Use a push coordinator with no duplicated polling for the reference Nebula, whose unsolicited status has been observed; retain one protocol-level bounded query/freshness policy. For future profiles, classify data fetching according to verified behavior. All entity state properties are non-blocking. Explicitly set unavailable on stale/lost communication. Capability flags must depend on validated profile, not generic Haier assumptions. No compressor-action inference from HVAC mode alone.

Diagnostics: connection state, last valid communication, state age, reconnect/timeout/error counters, sanitized cause and integration/protocol version. Redact MAC, local IP, hostnames, device names and any raw frames; logs must be rate-limited and safe for sharing. EN/IT config flow, reconfigure, errors and entity names.

## Decisions recorded — 2026-11-30

- Initial scope: plaintext word-based SmartAir2; independently testable internal Python asyncio library without separate packaging.
- Reliability: one supervised persistent session per device, bounded reconnection, availability after validated state and no replay of mutating commands.
- Off-state policy: never implicitly power on for temperature, fan or swing edits. If editing while off cannot be verified as safe, return a clear error; do not stage a command for later execution.
- Initial feature policy: essential climate controls and IR synchronization; AUTO/SMART, DRY and FAN_ONLY only if validated. Defer optional presets, telemetry and alternate dialects.
- Reliability and test gates remain mandatory. The provisional timing values above are engineering candidates, not hardware-validated constants.

## Phase 1 gate decisions

- [#2: protocol evidence](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/2): conservative contract agreed; outstanding physical validation in #5.
- [#3: licensing and attribution](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/3): MIT approved for original code; no upstream reuse.
- [#4: Home Assistant compatibility and tests](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/4): Core 2026.11.3 and test criteria agreed; hardware window still requires separate consent in #5.

[Phase 0 report](research/phase-0-it.md) contains detailed evidence. Official HA reference: [climate](https://contributors.home-assistant.io/core/entities/climate/), [config flow](https://contributors.home-assistant.io/core/integrations/config-flow/), [data fetching](https://contributors.home-assistant.io/core/integrations/fetching-data/), [diagnostics](https://contributors.home-assistant.io/core/integrations/diagnostics/). [HACS publishing requirements](https://www.hacs.xyz/docs/publish/integration/).

## Simulator-only adapter increment (2026-12-01)

The config flow accepts an explicit reference profile, literal IPv4 and normalized module identity; the development gate refuses non-loopback addresses, including direct config-entry setup. A shared lease prevents simultaneous sessions for the same host or MAC, including validation and reconfiguration. Each loaded entry owns one client through typed runtime data and a push-only coordinator; unload and HA shutdown close it. The climate entity exposes only confirmed state and advertises no writable features. Reported target, fan, and independent oscillation state are read-only attributes; unknown SMART semantics do not map to AUTO. All control services are rejected. Diagnostic output is an allowlist of non-identifying counters and freshness metrics. The manifest is development metadata, not release approval. No group encoder is present.
