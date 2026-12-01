# SmartAir2 LAN protocol evidence

**Status: source research plus target read/IR and existing LAN-write observations; not a vendor specification.** No live commands from the new project have been tested. All offsets are zero based.

Sources and exact revisions are in the [Phase 0 report](research/phase-0-it.md). The following is the common plaintext word-based variant found in the reviewed code and upstream fixture; initial ordinary framing has now been observed on the target; field semantics and mutations remain to be validated. See [Nebula passive observation 01](evidence/nebula-passive-01.md), [IR power-on observation 02](evidence/nebula-ir-on-02.md), [IR controls observation 03](evidence/nebula-ir-controls-03.md), [vertical cycle observation 04](evidence/nebula-ir-vertical-04.md), [horizontal cycle observation 05](evidence/nebula-ir-horizontal-05.md), [LAN group write observation 06](evidence/nebula-ha-temperature-06.md), [LAN power-off observation 07](evidence/nebula-ha-off-07.md) and [off-state edit observation 08](evidence/nebula-ha-off-edit-08.md). See the [Phase 1 validation matrix and passive capture procedure](protocol-validation.md).

## LAN envelope

TCP port 56800; 80-byte envelope followed by an inner frame. Request marker bytes 0–3: `00 00 27 14`; response: `00 00 27 15`. MAC as twelve uppercase ASCII hex chars at 40–51, sequence low byte at 75, inner length low byte at 79. Other bytes correspond to reserved/padding fields in the analyzed ordinary frames. Sequence wraps modulo 256. TCP receive chunks are not message boundaries.

## Inner frame, ordinary flags 0

- 0–1: FF FF; byte 2 length; byte 3 flags; 4–8 reserved (upstream captured status has nonzero byte 8); byte 9 frame type; 10–11 subcommand; remaining payload; final additive checksum.
- For the ordinary sample with flags 0, frame length = byte 2 + 3; checksum is sum of bytes from offset 2 up to (excluding) the checksum, modulo 256.
- A captured upstream status fixture has length 37 and matches its additive checksum; this is not a target-device capture.

| Operation | Observed subcommand | Ordinary inner length |
| --- | --- | --- |
| Read status | 4D01 | 13 |
| On | 4D02 | 13 |
| Off | 4D03 | 13 |
| Group set | 4D5F | 37 |
| Status report | 6D01 | 37 |

The target's six captured read cycles each contain type 02 / 6D01 with the query's sequence followed by type 06 / 6D01 with sequence zero, both valid 37-byte inner frames. Treat type 02 as the observed correlated read-status response and type 06 as the observed status report carrying sequence zero, not a mutation ACK. The upstream fixture uses type 06. In the six target cycles, the identities match and bytes 12–35 are identical; only inner type (offset 9) and checksum differ. The owner confirmed baseline displayed state. Observation 02 shows two unpaired type 06 reports with sequence zero, including an IR power-on status 803 ms before the next query; therefore treat validated type 06 as push state without requiring a matching request. Observation 06 verifies one 4D5F group write: type 02 / 6D01 echoed the write sequence with the applied setpoint and changed airflow word; a matching-data type 06 seq 0 followed. A preceding unrelated poll response still carried old state, so correlate and serialize transactions. Observation 07 also verifies dedicated OFF (4D03, 13 bytes) with matched type 02 / 6D01 applied state followed by identical-data type 06 seq 0; bit 0 clears while mode, fan, setpoint and oscillation word remain. ON and other mutation response semantics still require validation. Validate response types and subcommands as distinct fields. Accept only known valid combinations; do not infer all ACK mappings from this example.

Word-layout read offsets: current temperature 12–13, mode 22–23 (SMART 0, COOL 1, HEAT 2, FAN 3, DRY 4), fan 24–25 (HIGH 0, MEDIUM 1, LOW 2, AUTO 3), airflow-direction word 26–27 (vertical oscillation bit 0 and horizontal oscillation bit 1 verified on target), power/health flags 28–29 (power bit 0, health bit 3), extra flags 30–31, target temp 34–35 (+16 °C). Treat multibyte fields as big-endian where verified. Ambient-temperature interpretation differs: B/W V2 read the entire 16-bit word, D falls back to byte 15 when byte 13 is at most 10. Byte 15 may instead be outdoor temperature; do not implement that heuristic without evidence. The target baseline (word 19, byte 15 = 42) agrees with the owner's displayed ambient 19 °C; low/sentinel values and byte 15 meaning remain unresolved. Do not automatically expose extra flags/sensors without evidence. In observation 02, flags9 bit 4 dynamically toggled with unchanged power; its meaning and write semantics remain unknown. Observation 03 corroborates setpoint 25→24, fan LOW→MEDIUM and a change in airflow word 0000→0001 via IR push. The manufacturer manual and owner confirm cyclic fixed and oscillating positions on both axes; observation 04 verifies bit 0 as vertical oscillation (0003→0002 through the fixed positions→0003). Observation 05 independently verifies bit 1 as horizontal oscillation (0003→0001 through fixed positions→0003). No individual fixed angle is distinguished on either axis in the observed ordinary HEAT status block. Read map: 0000 neither, 0001 vertical only, 0002 horizontal only, 0003 both. Observation 06 confirms the existing group write changed 0003→0001 while editing temperature, clearing the unrelated horizontal bit; the new writer must preserve validated unrelated settings. Physical movement is not inferred from oscillator-enable bits. Complete safe group-write masks and behavior remain to be validated.

## Open questions and verification

- Ordinary target marker, length, flags, type, subcommand, checksum, read sequence behavior, identifier equality and 02/06 data equivalence verified for the captured baseline. Unsolicited status is demonstrated in IR power-on observation 02; 4D5F response/readback observed in observation 06; dedicated OFF verified in observation 07; compare ON and other mutation responses in further controlled observations.
- Verify temperature decoding, swing flags and mode/fan capabilities with the physical IR remote and display.
- Determine which group-command fields are legitimately writable and safe to preserve. Do not zero unrelated flags without verification and do not copy read-only/unknown words.
- The existing adapter's off-state temperature edit was observed to send no mutation, with the confirmed setpoint unchanged (observation 08). This does not establish a safe off-state wire command. Keep off-state edits fail-closed in the initial scope; validate safe timing for commands. Observation 07 records later poll latencies up to 1444.6 ms; do not assume a subsecond deadline or reconnect merely on a slower response.
- Ordinary target response checksums corroborated; malformed-data handling remains an automated test gate. Serial protocol work describes optional CRC and escaping; equivalence over LAN is not established. Reject unsupported flags/encodings until verified.
- Investigate alternate byte/nibble layout (6001) only in future scope. Never select or probe a mutating alternate opcode on unverified hardware.

Capture and fixture rules: use authorized, read-only observation initially, substitute synthetic identifiers, record frame context/version and expected decoded values, omit raw private addresses and tokens. Confirm license/notice requirements before reusing upstream fixture/code. Do not upload personal network captures.
