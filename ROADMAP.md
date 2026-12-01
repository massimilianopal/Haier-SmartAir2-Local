# Roadmap

**Current phase: 2 — implementation (offline).** Design gates #1–#4 accepted on 2026-12-01; Core 2026.11.3 and MIT confirmed. No production installation or public release is authorized at this point. GitHub Issues track decisions and work; this file records the milestone gates.

| Phase | Status | Exit criteria |
| --- | --- | --- |
| 0 — research | Complete for initial scope | Comparative source audit, documented evidence and open questions |
| 1 — design | Complete for constrained scope | Settle conservative protocol contract ([#2](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/2)), attribution/license ([#3](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/3)) and HA compatibility/test plan ([#4](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/4)) |
| 2 — implementation | In progress; offline read-only implementation and reference-version CI passed; remaining validation gated | Independent asyncio client, word codec, HA integration, diagnostics and translations; automated tests |
| 3 — verification | Simulator/CI verified; real-device window not authorized | Simulator/CI pass, hardware-profile/write safety ([#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5)), hardware test with approved rollback, offline/reconnect and stability checks |
| 4 — distribution | Not started | Explicit release/publication approval, license/notice clearance, installable HACS artifact, documentation |

The [protocol contract](docs/protocol-contract.md) separates offline implementation from permission to transmit candidate group writes; all unvalidated controls stay disabled, and no new client connects to physical hardware without separate approval.

## Planned 0.1.0 (approved scope)

- Plaintext word-based SmartAir2 over TCP 56800, with a tested device profile.
- On/off, current and target temperatures, heating/cooling, supported fan speeds, vertical swing, physical IR state updates.
- UI setup, IP reconfigure, MAC-backed identity, multi-device isolation, availability, EN/IT, redacted diagnostics.
- One supervised session per device, bounded timeouts/backoff with jitter, validated frames, serialized transactions, no mutation replay.
- Automated simulator and regression tests, support matrix, migration and rollback plan.
- Temperature, fan and swing edits must never implicitly power on the unit; if safe off-state editing is unsupported, return a clear error without staging or replaying changes.
- AUTO/SMART, DRY and FAN_ONLY are conditional on hardware validation and appropriate HA semantics.

## Deferred

Byte/nibble dialect (6001), extra presets and telemetry, horizontal swing, discovery, external PyPI packaging and official HACS catalog submission. Expansion requires real hardware evidence.

Cloud, account authentication and hardware modifications are not part of the design.

## Release policy

0.1.0 is an experimental release, not a stability certification. Before making the repository public or installing on the production HA server, agree the procedure with the owner. Keep tag and manifest versions synchronized; do not publish a tag or release before the gate has passed.
