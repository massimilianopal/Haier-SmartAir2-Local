# Nebula LAN HEAT-on observation 09

**Date:** 2026-12-01. **Evidence class:** owner-provided sanitized packet-summary output and corroborating HA display, not a raw capture or a new-client test.

## Context

Reference Nebula with the owner's existing patched LAN adapter. The prior separate observation 08 showed OFF with retained HEAT (2), MEDIUM (1), swing word 0001, target 23 °C and ordinary ambient 17 °C. For this capture the owner selected the HEAT/flame control in HA, not a generic turn-on button. HEAT was already retained. The capture-relative time starts at the first observed TX; there is no pre-ON status inside this capture. No new connection or independent protocol implementation was used.

## Summary

- 72 packets, 24 payload-bearing packets, no detected TCP gaps; one TCP flow, 24 candidate complete application frames.
- All 24 ordinary frames passed the summary's wire/checksum, MAC-format and sequence-high-zero checks. All 16 RX identity comparisons matched the session's last TX identifier.
- Eight TX: one 4D02, one 4D5F, six 4D01. Sixteen RX: eight matched type 02 / 6D01 and eight type 06 / 6D01 seq 0.
- All eight 02/06 pairs carried identical status data; only inner type offset 9 differed before the checksum.

| Relative time (s) | Direction | Seq | Type | Opcode | Inner length | Interpretation |
| --- | --- | --- | --- | --- | --- | --- |
| 0.000 | TX | 117 | 01 | 4D02 | 13 | Explicit power-on |
| 0.300 | TX | 118 | 01 | 4D5F | 37 | Group set: HEAT, MEDIUM, swing 0001, power 1, setpoint 23; outgoing words 9/10/11 = 0001/0000/0000 |
| 0.324 | TX | 119 | 01 | 4D01 | 13 | Query |
| 0.407 | RX | 117 | 02 | 6D01 | 37 | Matched ON status; 406.6 ms after TX |
| 0.458 | RX | 0 | 06 | 6D01 | 37 | Same data, 51.2 ms later |
| 0.900 | RX | 118 | 02 | 6D01 | 37 | Matched group status; 599.3 ms after TX |
| 0.951 | RX | 0 | 06 | 6D01 | 37 | Same data, 51.2 ms later |
| 1.343 | RX | 119 | 02 | 6D01 | 37 | Matched poll status; 1018.9 ms after TX |
| 1.394 | RX | 0 | 06 | 6D01 | 37 | Same data, 51.2 ms later |

Five subsequent polls (seq 120–124) at approximately 15.324, 30.325, 45.325, 60.325 and 75.326 s received valid matched 02/06 pairs, with respective 02 latencies 419.4, 486.8, 708.2, 728.1 and 409.0 ms. No additional unpaired push was seen. All sixteen RX frames showed the following same decoded values:

| Field | Reported |
| --- | --- |
| Ambient word / byte 13 | 17 / 17 |
| Byte 15 (opaque) | 40 |
| Mode | 2 (HEAT) |
| Fan | 1 (MEDIUM) |
| Airflow word | 0001 (vertical oscillator enabled, horizontal disabled) |
| Flags word 9 | 0001 (power on) |
| Flags word 10 | 0000 |
| Target | 23 °C |

The HA display agreed: HEAT, 23 °C target, 17 °C ambient, MEDIUM, Vertical. This corroborates the configured state, not actual compressor or louver movement.

## Conclusions and limits

- Dedicated 4D02 with ordinary flags 0 receives a same-sequence, identity-matched 02/6D01 status reporting power on with the previously retained mode, fan, target and oscillator settings. Its matching 06/6D01 push follows. No distinct ACK is shown. Recognize 02 as the correlated status and 06 as push state, not transaction completion.
- The existing adapter issued three requests before the first response. The group set appeared redundant in this already-retained HEAT scenario: both correlated mutation responses have the same decoded state. This is **not** an isolated ON-only experiment; both group set and poll had been transmitted by the time the first status arrived. Do not claim that skipping them is physically verified, or infer behavior when the requested mode differs from the stored mode.
- Design candidate: serialize queries and mutations, confirm the dedicated ON result before deciding whether another command is necessary, and evaluate desired vs confirmed state. Any group write requires independent write-mask validation and explicit hardware-test approval; avoid clearing unrelated settings. No fixed 300 ms delay substitutes for confirmation; no mode-change-from-OFF, isolated power command, low-temperature/sentinel or alternate-profile claim follows from this trace.
- All data here are sanitized summary fields and relative times. No capture, addresses, identifiers or screenshot is retained in the repository. No action was sent by the new project.
