# SmartAir2 LAN protocol evidence

**Status: research notes, not a vendor specification.** No live commands from the new project have been tested. All offsets are zero based.

Sources and exact revisions are in the [Phase 0 report](research/phase-0-it.md). The following is the common plaintext word-based variant found in the reviewed code and upstream fixture; it must be checked against sanitized target-device observations. See the [Phase 1 validation matrix and passive capture procedure](protocol-validation.md).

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

The status frame in the upstream fixture uses type 06 and subcommand 6D01; the upstream simulated ACKs are not evidence of distinct physical ACK types. Validate response types and subcommands as distinct fields. Accept only known valid combinations; do not infer all ACK mappings from this example.

Word-layout read offsets: current temperature 12–13, mode 22–23 (SMART 0, COOL 1, HEAT 2, FAN 3, DRY 4), fan 24–25 (HIGH 0, MEDIUM 1, LOW 2, AUTO 3), swing 26–27 (vertical bit 0), power/health flags 28–29 (power bit 0, health bit 3), extra flags 30–31, target temp 34–35 (+16 °C). Treat multibyte fields as big-endian where verified. Ambient-temperature interpretation differs: B/W V2 read the entire 16-bit word, D falls back to byte 15 when byte 13 is at most 10. Byte 15 may instead be outdoor temperature; do not implement that heuristic without evidence. Confirm on target device. Do not automatically expose extra flags/sensors without evidence.

## Open questions and verification

- Verify target response marker, length, type, subcommand, MAC and sequence behavior; compare valid and unsolicited status with commands.
- Verify temperature decoding, swing flags and mode/fan capabilities with the physical IR remote and display.
- Determine which group-command fields are legitimately writable and safe to preserve. Do not zero unrelated flags without verification and do not copy read-only/unknown words.
- Determine off-state setting behavior without uncontrolled power-on, and safe timing for commands.
- Corroborate valid response checksum and malformed-data handling. Serial protocol work describes optional CRC and escaping; equivalence over LAN is not established. Reject unsupported flags/encodings until verified.
- Investigate alternate byte/nibble layout (6001) only in future scope. Never select or probe a mutating alternate opcode on unverified hardware.

Capture and fixture rules: use authorized, read-only observation initially, substitute synthetic identifiers, record frame context/version and expected decoded values, omit raw private addresses and tokens. Confirm license/notice requirements before reusing upstream fixture/code. Do not upload personal network captures.
