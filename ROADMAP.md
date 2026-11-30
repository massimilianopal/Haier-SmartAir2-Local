# Roadmap

**Current phase: 1 — design.** No production installation or public release is authorized at this point. GitHub Issues track decisions and work; this file records the milestone gates.

| Phase | Status | Exit criteria |
| --- | --- | --- |
| 0 — research | Complete for initial scope | Comparative source audit, documented evidence and open questions |
| 1 — design | In progress | Approve v0.1.0 scope, architecture and safety semantics; settle protocol evidence, attribution and test plan |
| 2 — implementation | Blocked on design approval | Independent asyncio client, word codec, HA integration, diagnostics and translations; automated tests |
| 3 — verification | Not started | Simulator/CI pass, hardware test with approved rollback, offline/reconnect and stability checks |
| 4 — distribution | Not started | Explicit release/publication approval, license/notice clearance, installable HACS artifact, documentation |

## Planned 0.1.0 (proposal)

- Plaintext word-based SmartAir2 over TCP 56800, with a tested device profile.
- On/off, current and target temperatures, heating/cooling, supported fan speeds, vertical swing, physical IR state updates.
- UI setup, IP reconfigure, MAC-backed identity, multi-device isolation, availability, EN/IT, redacted diagnostics.
- One supervised session per device, bounded timeouts/backoff with jitter, validated frames, serialized transactions, no mutation replay.
- Automated simulator and regression tests, support matrix, migration and rollback plan.
- AUTO/SMART, DRY and FAN_ONLY are conditional on hardware validation and appropriate HA semantics.

## Deferred

Byte/nibble dialect (6001), extra presets and telemetry, horizontal swing, discovery, external PyPI packaging and official HACS catalog submission. Expansion requires real hardware evidence.

Cloud, account authentication and hardware modifications are not part of the design.

## Release policy

0.1.0 is an experimental release, not a stability certification. Before making the repository public or installing on the production HA server, agree the procedure with the owner. Keep tag and manifest versions synchronized; do not publish a tag or release before the gate has passed.
