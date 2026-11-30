# Nebula observation 02 — physical IR power on

Date: 2026-11-30. Target: same owner's primary Nebula / factory Wi-Fi module. Stage B, controlled observation using existing integration. The owner turned on the appliance by the original remote; Home Assistant displayed the new state approximately 4–5 seconds later (owner estimate). No extra LAN client or SmartAir2 app interaction was part of the procedure. No exact IR keypress time was recorded; capture timestamps below are relative to first observed packet.

## Capture results

76 packets, 26 payload-bearing packets, zero detected TCP gaps, one observed TCP flow; all 26 candidate frames pass ordinary framing/direction/checksum and have valid identifier syntax and zero high sequence bytes. Eight routine query/02/06 cycles with matching identifier and matching data, plus two unpaired type 06 / 6D01 reports with sequence zero. Paired type 02 delay: 381.2–558.5 ms (mean 437.8 ms). Follow-up 06 delay after 02: 41.1–59.0 ms (mean 50.3 ms).

| Time relative s | Observed operation/state | Evidence |
| ---: | --- | --- |
| 0.459 | Routine 06: off, ambient word 19, flags9 0000 | After query |
| 15.433 | Routine 06: unchanged off | After query |
| 29.198 | 06, seq 0: power on, flags9 0001 | No intervening captured TX; 13.765 s after last paired 06, 0.803 s before next query |
| 30.001 | Next routine query | TX 4D01 |
| 30.550 | 02 response: power on | Confirmed by poll |
| 45.382 | 02 response: ambient word 18, flags9 0011 | Power still on, bit 4 has become set |
| 75.477 | Routine 06: power on, flags9 0011 | After query |
| 81.874 | 06, seq 0: flags9 0001 | No intervening TX, bit 4 cleared while power remained on |
| 90.395 | 02 response: flags9 0001 | Confirmed by poll |
| 105.612 | Last paired 06: power on, flags9 0001 | Heat, low fan, swing off, setpoint 25 °C unchanged |

No LAN mutation was observed. The type 06 reports at 29.198 and 81.874 are not the paired immediate follow-up to a query. The first coincides with the owner's physical IR power-on and precedes the next query; later poll confirms it. The second shows an autonomous status change while still powered. This is target evidence for unprompted status updates on the existing TCP connection. The helper version used verified MAC equality for eight paired cycles, but only identifier syntax for the two unpaired reports; the updated helper can compare the observed identity for every RX. The test does not establish universal spontaneous-update timing, exact IR latency, or action acknowledgments.

## Field evidence

- Power bit 0 transitions from 0 to 1 on the reported IR power-on.
- Word 9 bit 4 varies independently of power (0000 → 0001 → 0011 → 0001). Treat as unclassified dynamic state; do not map to compressor action or assume it is writable. The Stage A off baseline had bit 4 set, so it is not an on/off flag.
- Candidate ambient word changes from 19 to 18; byte 15 remains 42. This supports keeping the fields distinct; not a calibrated sensor check and no evidence for values at or below 10 °C.
- Mode heat, fan low, vertical swing off and setpoint 25 remain unchanged.

## Design decision from evidence

Use valid unsolicited type 06 status as push data when identity, frame/dialect and freshness checks pass. Preserve the periodic read-status query for connection supervision and missed updates; do not rely on push alone or start duplicate HA polling. Type 06 with sequence zero must not satisfy an unrelated transaction even when request sequence wraps to zero. Deduplicate comparable state, not by sequence alone; duplicate report following type 02 must not hide a real change. Do not infer mutating ACKs from read or IR reports.

Next: separate IR setpoint/fan/swing observations, then controlled observation of existing integration LAN commands with the owner. No new integration runtime implementation or direct writes.
