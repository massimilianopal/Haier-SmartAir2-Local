# Nebula observation 06 — existing HA group temperature write

Date: 2026-11-30. Owner-approved normal operation using the existing patched integration while the target was on in HEAT with both oscillations enabled. The owner changed only target temperature 24→23 °C via HA and reported that both axes physically stopped moving afterward. No additional client or experimental command.

## Wire observations

75 packets, 27 packets with payload, zero detected TCP gaps, one TCP flow; all 27 candidate frames pass ordinary framing/direction/checksum. Six read requests and one group write, each paired with type 02 / 6D01 followed by identical-data type 06 / 6D01; six further 06 reports including the initial one before a reference TX. All 19 subsequent RX identifiers match reference TX identity.

| Relative s | Direction | Type/subcommand | Observation |
| ---: | --- | --- | --- |
| 30.145 | RX | 06 / 6D01 | Stable 24 °C setpoint, fan 1, swing 0003, flags9 0011, power on |
| 30.803 | TX | 01 / 4D01 | Poll starts, sequence alias Q |
| 31.244 | TX | 01 / 4D5F | Group write starts, separate sequence alias W, len 37, checksum DB valid. Mode 2, fan 1, swing 0001, flags9 0001, flags10/word11 zero, target 23, power 1 |
| 31.403 | RX | 02 / 6D01 | Matches Q, 600.3 ms after query, still target 24, swing 0003 |
| 31.454 | RX | 06 / 6D01 | Seq 0; identical data to Q |
| 31.897 | RX | 02 / 6D01 | Matches W, 653.2 ms after group write, target 23, swing 0001, flags9 0011; only data bytes 27 and 35 changed |
| 31.948 | RX | 06 / 6D01 | Seq 0; data identical to W, 51.2 ms after 02 |
| 38.356–76.262 | RX | 02/06 / 6D01 | Later spontaneous reports and paired polls retain target 23 and swing 0001 |

## Confirmed collateral change

The existing integration's LAN group payload changes the airflow word from the last observed 0003 to 0001 even though the user changed only temperature. Device-correlated 02 response, 06 report and subsequent queries confirm bit 1 was cleared. This is a target-verified unrelated horizontal oscillator setting change, not only a static code inference. Vertical bit 0 remains set in the returned configuration. The owner observed both axes physically stop, but the capture cannot distinguish immediate louver movement caused by the group command from normal changes in heating demand after lowering setpoint below current measured temperature. Never equate enabled oscillation setting with currently moving motor.

TX flags9 0001 differs from preceding RX 0011, yet the immediate status response retains 0011. Thus bit 4 did not simply adopt the written zero during this exchange; it still varies independently later. Do not classify it as writable or as a specific compressor state.

## Transaction semantics verified for this group write

- Type 02 / 6D01 with the current request's matching identity and sequence can carry applied state for 4D5F, not merely transport ACK; check requested postcondition and other known settings. The following type 06 is state with sequence zero.
- The query Q and group write W were outstanding simultaneously: W TX precedes Q RX by about 159 ms. A stale poll response after W TX still contains pre-write state. Do not complete or misclassify a mutation from that response. New client must serialize poll and writes, correlate expected response by session, identity, class/opcode and sequence, and verify actual postcondition; do not automatically replay uncertain writes.
- The selected observed write proves that 4D5F can set target temperature and clear horizontal oscillation bit. It does not prove that setting both oscillation bits in a new writer is safe/preserves them, nor establish every other word's write semantics. Classify safe masks conservatively and validate in a later approved experimental hardware test.

Next: separately observe a normal power-off command via the existing HA integration, including response and postcondition. Off-state parameter edits are separate and may power on via existing integration; do not test without explicit owner agreement.
