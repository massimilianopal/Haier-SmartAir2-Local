# Nebula observation 05 — complete horizontal louver cycle

Date: 2026-11-30. Same target and existing patched integration. Owner reported starting with horizontal oscillation, then both horizontal louver groups stopped at center, then fixed directions from fully left progressively right, finally back to oscillation. Vertical oscillation was held unchanged. Individual fixed-position timestamps and exact group angles were not independently recorded.

## Wire results

152 packets, 52 payload-bearing packets, zero detected TCP gaps, one observed flow and 52 complete candidate frames. All pass ordinary framing/direction/checksum and all 36 RX identities match the observed session. Sixteen paired read cycles with matching data and identifier, four additional type 06 status reports. No LAN mutation.

| Relative time s | Airflow word (inner 26–27) | Observed/owner-reported state |
| ---: | --- | --- |
| 0.402 | 0003 | Both oscillations active, starting horizontal cycle |
| 12.263 | 0001 | Horizontal fixed center; changed data offsets 15 and 27 |
| 12.263–112.238 | 0001 until return | Fixed portions, center/left/right; no further change in airflow word |
| 112.238 | 0003 | Horizontal oscillation restored; sole changed data offset 27 |
| 225.481 | 0003 | Final status, both oscillations active |

Only inner offsets 13, 15, 27 and 29 changed in the entire capture. No observed ordinary status changes distinguish the individual horizontal fixed positions. This applies to the tested HEAT sequence; no inference about other opcodes, alternate modes or write behavior.

## Reference word map from independent axis cycles

| Word | Vertical oscillation (bit 0) | Horizontal oscillation (bit 1) |
| --- | --- | --- |
| 0000 | off | off |
| 0001 | on | off |
| 0002 | off | on |
| 0003 | on | on |

All four values have been observed in target captures. [Observation 04](nebula-ir-vertical-04.md) independently toggles bit 0 across the vertical cycle while bit 1 remains set. Observation 05 independently toggles bit 1 across the horizontal cycle while bit 0 remains set. Thus both oscillation bits are verified for status reading. Neither cycle reveals the individual fixed-angle selection.

Group write behavior remains unverified. The existing ddnlv source constructs the entire swing word as 0000 or 0001, so a routine unrelated parameter command could clear horizontal oscillation; this is a concrete risk to test under owner supervision, not an asserted live outcome. The new codec must understand both bits, avoid unrelated-axis changes and defer unsupported fixed-angle features. Horizontal write/UI remains outside the approved initial feature scope unless explicitly reconsidered after write validation.

Next: owner-approved observation of one ordinary LAN temperature change in the existing integration, starting with the unit on and both oscillations active, followed by a readback and visual check of both axes. No new client or direct experimental write.
