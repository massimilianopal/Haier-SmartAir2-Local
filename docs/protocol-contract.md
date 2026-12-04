# Phase 1 protocol contract — conservative initial profile

> Historical design/test baseline (2026-12-01). For the current release scope, physical results and remaining limitations, see [implementation status](implementation-status.md) and [roadmap](../ROADMAP.md).

**Design decision (2026-12-01), not an implemented codec or hardware certification.** Evidence: [protocol notes](protocol.md), [observations 01–09](protocol-validation.md) and [architecture](architecture.md). Applies only to the initial Nebula word-layout profile. The owner agreed to proceed with a constrained design; live validation is tracked separately in [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5). No test client, physical writes or release are authorized here.

## Framing and identity

- Only TCP 56800, ordinary plaintext 80-byte LAN envelope, complete direction marker 0x2714 (TX) / 0x2715 (RX), exact normalized 12 uppercase ASCII hex identity at envelope offsets 40–51, zero high sequence/length bytes in the known variant, sequence byte 75 and inner length byte 79. Never use message boundaries from TCP reads. Bounded buffer, complete frame checks before parsing; reject unknown flags/layouts rather than guessing. Unknown reserved bytes are not asserted zero without evidence.
- Ordinary inner fields: FF FF, one-byte length at 2 (total inner bytes = length + 3), flags = 0, type at 9, opcode 10–11, final checksum = sum of inner bytes 2 through penultimate modulo 256. Supported requests: type 01 / 4D01, 4D02, 4D03 (13 bytes), and candidate 4D5F (37 bytes). Valid state RX: 37-byte 02/6D01 with associated sequence, or 06/6D01 with seq 0. No other combinations accepted as applied state or standalone ACK.
- Require explicit reference-profile selection and known MAC, not automatic detection from app name, open port or frame length. A semantically valid read response is necessary but does not prove a distinct variant. Unsupported variants (including byte/nibble 6001, CRC/escaping and encrypted protocols) are out of scope. Never transmit an alternate mutation as a probe.

## Read and write evidence separation

| Field | Decoder design | Writer gate |
| --- | --- | --- |
| Ambient word 12–13 | Big-endian ordinary temperature; observed 17–26 °C. For initial implementation accept ordinary 0-high-byte readings 11–50 °C as an explicit provisional plausibility policy (not a measured sensor range); outside this guard return unknown for ambient, not a fabricated temperature. No byte 15 fallback | Never write |
| Word 14–15 and other telemetry | Opaque; do not expose as sensors | Never echo |
| Mode 22–23 | Enumerated SMART 0, COOL 1, HEAT 2, FAN 3, DRY 4 from source agreement; HEAT corroborated on target. Unknown enum must not be coerced | Only validated mode/capability; HEAT/COOL planned, changing mode not yet proven |
| Fan 24–25 | HIGH 0, MEDIUM 1, LOW 2, AUTO 3 from source agreement; MEDIUM/LOW corroborated | Only validated mode/fan combinations |
| Airflow 26–27 | Word bit 0 vertical oscillation, bit 1 horizontal oscillation independently verified. Fixed angles not distinguishable. Cannot infer physical movement. Unknown bits remain opaque | Change only requested verified oscillator bit, retain other verified bit; if any unknown feature cannot be preserved safely, do not send |
| Flags 28–29 | Power bit 0; dynamic bit 4 changes separately. Health and other fields source candidates, not verified support | Dedicated power commands preferred. No copying dynamic/read-only bits; unknown writable-feature state blocks group write until a validated policy exists |
| Extra words 30–33 | Opaque | No auto-copy or blind zeroing |
| Setpoint 34–35 | Big-endian +16 °C; observed 23–25, source candidate 16–30 whole-degree | Validate model/mode range and step before enabling setter; no silent clamp |

Unknown ambient telemetry may be represented as `None` with still-valid power/mode state; lack of independently confirmed required settings or unknown dialect cannot authorize dependent writes. A recognizable known enum from the source map is not equivalent to an enabled HA control. Profile capability gates are independent of decoded values.

## State machine and transaction invariant

- One supervisor, one reader, one in-flight request per device, including heartbeat. Queue/lock bounded and cancellations explicit. Register the expected reply before writing; use monotonic deadlines. Session generation isolates replies and futures from closed sessions.
- Type 02 accepted only when identity, generation, type, opcode and sequence match the sole pending request. Correlate with request context and check meaningful postconditions. Unexpected/stale 02 must not overwrite confirmed state or complete a future.
- Type 06 seq zero reports update confirmed state only when frame and identity are valid for the active session; never complete a pending mutation. Paired duplicates can refresh communication freshness without generating duplicate HA state changes. A validated unpaired push may reflect IR changes. A packet report cannot prove compressor status or physical louver movement.
- On a mutation deadline, fail that request as uncertain; invalidate dependent writes, discard pending jobs rather than replay, retire the ambiguous session before reusing sequence values, and perform bounded read-only synchronization. A new request requires READY/fresh state and new user intent; no automatic retry of a mutation. On EOF/RST, stop reading immediately, close the stream, and back off before reconnecting. Queries may resume safely after sync.
- A matched status with wrong postcondition is not success; surface an explicit failure, refresh state, never assert optimistic values. Command order for deliberate power-on: dedicated ON, wait for correlated confirmed state; if retained settings already satisfy request, no group write. Independently validate isolated ON (observation 09 did not isolate it). If a different HVAC mode is requested, validate the entire intended operation before any power-on; if a safe group path is not yet available, reject without first turning the unit on. OFF is dedicated and preserves stored settings; no hidden group write.
- Changes to target/fan/swing while OFF: return clear error, zero mutation TX; no deferred write, hidden power-on or replay. Unsupported mode/capability/unknown feature state also fails before any write.

## Staged implementation and safety boundary

Phase 2 may implement and test the independent framing, state decoder, session/power candidates, simulator and HA adapter in a controlled development environment. A **pure candidate** group-payload builder may be modeled in simulator-only tests if its assumptions are explicitly labeled, but no normal runtime API may transmit 4D5F until a per-profile mask has been reviewed and the live gate passed. No guessed commands, no broad unknown-status echo, no hidden experimental mode exposed to users. Initial HA capability flags must not advertise unvalidated setters.

The simulator verifies software invariants, not appliance compatibility. A later owner-approved isolated hardware procedure (after CI and rollback readiness) must review the exact candidate payload before a test write, check resulting settings and both oscillator bits, and stop on unintended changes. Unknown masks, capabilities, ranges, byte 15 and low/sentinel ambient semantics remain tracked in [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5). Off-state mutation, alternate dialects, horizontal UI and fixed-angle writes are deferred, not prerequisites for a safe bounded release. `0.1.0` remains an experimental delivery target, not a promise of any unvalidated feature.
