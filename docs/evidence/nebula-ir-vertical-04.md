# Nebula observation 04 — complete vertical louver cycle

Date: 2026-11-30. Same target and existing patched integration. The owner discarded the first attempt after accidentally pressing the horizontal control and restarted the passive capture. The second capture started with vertical oscillation, advanced from the lowest fixed position through progressively higher fixed positions, and returned to vertical oscillation. Only the second capture is analyzed; the exact horizontal physical orientation and individual fixed-position timestamps/count were not independently recorded.

## Wire results

128 packets, 46 payload-bearing packets, zero detected TCP gaps, one observed flow, 46 complete candidate frames. All pass ordinary framing/direction/checksum and all received identifiers match the observed session. Twelve read cycles with matching 02/06 data and identifier; ten additional unpaired type 06 status reports. No LAN writes.

| Relative time s | Airflow word (inner 26–27) | Observed/owner-reported state |
| ---: | --- | --- |
| 0.611 | 0003 | Initial vertical continuous oscillation |
| 21.890 | 0002 | First fixed position, lowest; sole changed data offset 27 |
| 27.140–119.338 | 0002 | Fixed-position portion of full cycle; upward steps observed by owner |
| 120.595 | 0003 | Returned to oscillation; sole changed data offset 27 |
| 165.561 | 0003 | Ending state, oscillation |

Across the entire capture, the only changing inner data offsets were 13 (ambient word low byte), 15 (unknown reading), 27 (airflow group low byte), and 29 (dynamic flags9 low byte). No other observed data changes identify the individual fixed inclinations. This is evidence that the ordinary 6D01 status reports in this HEAT cycle distinguish oscillation on/off, but not individual fixed vertical positions; it is not proof no other protocol operation could expose angles or that every other mode behaves identically.

## Interpretation and implications

- Target-verified vertical oscillation flag: group 8 bit 0, mask 0x0001. `0003` has bit 0 set while vertical oscillation is active, `0002` clears it throughout fixed positions. The second bit remains set through the whole vertical cycle.
- Bit 1 (mask 0x0002) is a strong horizontal-oscillation candidate: upstream descriptions agree and the earlier accidental horizontal press preceded a baseline change from 0001 (observation 03) to 0003. An isolated horizontal cycle is required before marking bit 1 verified; do not infer the exact physical orientation from the accidental press.
- The reviewed ddnlv reader's any-nonzero low byte test would incorrectly mark vertical oscillation active with 0002; its group setter emits only 0000/0001 for this word and may overwrite the unrelated horizontal flag. This is a source-derived potential behavior, not yet an observed LAN write effect.
- Decode vertical state using the specific bit, never the truthiness of the entire word. Do not expose individual fixed inclinations as selectable or report a chosen angle until separate evidence exists. A fixed-position state with swing disabled does not encode which fixed orientation was chosen. A later group write must not gratuitously change the other axis; verify its safe write semantics first.
- Next: independently cycle horizontal positions in the same HEAT mode with vertical oscillation unchanged; record starting actual orientation, sequence, and any additional modes. Do not change scope automatically: horizontal control and fixed-angle features remain conditional/deferred; evidence helps avoid collateral mutation even in 0.1.0.
