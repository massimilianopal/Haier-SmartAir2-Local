# Nebula passive observation 01 — routine status polling

Date: 2026-11-30. Target: owner-operated Haier Nebula AS15NS1HRA-WF, original WN4616A / 0011800292B / KZW-W001. Evidence: owner-provided sanitized offline summary of a 90-second passive capture of the existing patched third-party integration. No new client or injected command. Capture file remains private on the owner's HA system. This is target evidence for the wire protocol, not a test of the new integration.

## Capture summary

- 54 packets captured, 0 kernel drops reported, 18 packets with TCP payload, 0 detected TCP gaps, one observed TCP endpoint tuple, 18 complete candidate application frames.
- All 18 frames passed ordinary framing, direction and additive checksum checks; all envelope identifiers were syntactically hexadecimal and sequence high bytes were zero. On reanalysis, all six request/02 and 02/06 pairs matched the normalized envelope MAC identifier; no actual identifier is recorded here.
- Six routine queries at intervals of 15.000–15.001 s (observed, not a required runtime constant). Each was type 01 / 4D01, marker 2714, inner length 13, flags 00, length byte 0A, checksum 59.
- Each query was followed by a type 02 / 6D01 response with matching sequence, then type 06 / 6D01 with sequence zero. Both had marker 2715, inner length 37, flags 00, length byte 22. Checksums 6C and 70 respectively, all matched independently calculated values.
- Both response classes had identical data bytes (offsets 12–35) in every cycle. The offline comparator found only inner offset 9 (frame type) different before the checksum in each 02/06 pair. The checksum difference is therefore explained by frame type in these six pairs. All decoded fields were stable.

| Cycle | Query relative s | Type 02 delay ms | Type 06 delay ms | Type 06 after 02 ms |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.000 | 420 | 471 | 51 |
| 2 | 15.001 | 487 | 538 | 51 |
| 3 | 30.001 | 379 | 431 | 52 |
| 4 | 45.002 | 402 | 460 | 58 |
| 5 | 60.002 | 471 | 522 | 51 |
| 6 | 75.003 | 404 | 461 | 57 |
| Range | — | 379–487 | 431–538 | 51–58 |
| Mean | — | 427.2 | 480.5 | 53.3 |

Timing is based on the relative timestamps emitted by the capture helper, with millisecond rounding.

## Observed state (both types 02 and 06)

| Word or byte | Observed | Interpretation under current candidate codec |
| --- | --- | --- |
| 12–13 | 19 (byte 13 = 19) | Ambient 19 °C, owner corroborated displayed value |
| 15 | 42 | Unknown additional field; never silently use as ambient fallback |
| 22–23 | 2 | HEAT |
| 24–25 | 2 | LOW fan |
| 26–27 | 0000 | Vertical swing off |
| 28–29 | 0010 | Power bit 0 clear; **bit 4 set**, meaning and write semantics unknown |
| 30–31 | 0000 | No known extra flags set in this observation |
| 34–35 | decoded 25 °C | Setpoint candidate |

The owner confirmed that the displayed state corresponds to power off, ambient 19 °C, setpoint 25 °C, heat, low fan and vertical swing off. This corroborates the candidate word mapping for those values, not a calibrated independent temperature measurement. One steady-state sample cannot settle low-temperature sentinels, nonzero higher bytes, all supported values, off-state editing or write masks.

## Design consequences

- Recognize two distinct incoming status-related classes rather than enforcing type 06 only; type 02 is the observed correlated read-status response, type 06 is the observed status report carrying sequence zero regardless of the six request sequences. Type 06 can occur after a poll and is not proven spontaneous/IR-triggered from this capture.
- No seq-only transaction completion: require recognized response class, opcode, device identity, active session generation and expected sequence. Type 06 must not resolve a pending query or mutation solely by matching sequence 0 (including wrap to 0).
- The ordinary read-status exchange on the target is now verified for this captured baseline: both status data blocks and identities matched, and the owner corroborated displayed values. A read response is not a mutation ACK. No on/off/group write sample was captured.
- Do not use blanket zeroing or blindly replay unknown flag word 0010. The writable mask remains unresolved, coherent with the approved safety policy.
- Keep conservative provisional timeout/backoff values; six subsecond responses are not enough to choose final timeout.

Stage A baseline read evidence complete. Next: subsequent IR and command observations require a separate controlled window; investigate the write mask and remaining temperature interpretation questions without guessing.
