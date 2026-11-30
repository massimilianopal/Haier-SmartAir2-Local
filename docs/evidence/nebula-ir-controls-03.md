# Nebula observation 03 — IR setpoint, fan and airflow direction

Date: 2026-11-30. Target: owner's Haier Nebula AS15NS1HRA-WF and original WN4616A module. Controlled observation of physical remote actions with the existing patched integration. No additional network client; no LAN mutation observed.

## Capture summary

- 112 packets; 41 payload-bearing packets; zero detected TCP gaps; one observed TCP flow and 41 complete candidate frames, all passing ordinary framing and checksum checks.
- Ten read cycles, each containing a type 02 response with echoed sequence followed by an identical-data type 06 report with sequence zero; all paired normalized identifiers matched. There were eleven additional type 06 reports outside the immediate pairs (one at the start of the capture, before a reference TX existed; the other ten matched the session's observed identifier).
- No remote identifier or private address is recorded. Timing is relative to the first observed payload; operator keypress times were approximate.

| Relative s | Observed change | Confirmation |
| ---: | --- | --- |
| 0.000 | Baseline: heat, powered, ambient word 23, setpoint 25, fan 2, airflow word 0000 | Later query confirms |
| 29.904 | Setpoint 25 → 24 | Unpaired type 06, identity matched; next poll consistent |
| 57.982 | Fan word 2 → 1 (LOW → MEDIUM) | Unpaired type 06, identity matched; next poll consistent |
| 82.840 | Airflow word 0000 → 0001 | Unpaired type 06, identity matched; next poll consistent |
| 142.622 | Final: heat, powered, ambient word 21, setpoint 24, fan 1, airflow word 0001 | Last observed report |

Other spontaneous reports changed ambient reading (range 21–24) and flags9 bit 4; byte 15 was 41 throughout this capture. These are not equivalent to the intended IR changes. Status read values and push behavior are corroborated; LAN write behavior is still unverified.

## Airflow direction correction

The owner clarified that both axes have cyclic remote controls: multiple fixed orientations, continuous swing and return to the beginning of the cycle; horizontal direction has additional options. This is not a simple physical on/off button. In this capture, airflow word (inner bytes 26–27, group 8) moved from 0000 to 0001, but the exact display symbol/physical position selected was not recorded separately. Until mapped, do not assume 0001 necessarily represents continuous vertical oscillation, and do not claim every fixed position is reported or writable over LAN.

Manufacturer-authored [Haier operation manual 0010580715](https://visualizador.serviplus.com.mx/datos_pt/AIAC/manuales/ManualUsuario_0010580715.pdf), cover lists AS15NS1HRA-WF, English printed page 4, shows independent vertical/horizontal controls and differing vertical sequences for COOL/DRY, HEAT and SMART. This establishes remote capabilities, not LAN encoding. Physical airflow direction must be validated on the target, and the louvers should be moved only using normal controls.

## Next controlled mapping

Keep the unit on in HEAT, setpoint and fan unchanged. Record the vertical symbol and actual state (fixed direction versus continuous oscillation) before capture; then press the vertical button once every 20 seconds from +20 s, recording the displayed symbol/position after each single press until the original symbol returns. Observe each state before advancing; do not operate the horizontal button or HA during this capture. Capture for up to 180 s; stop advancing by +160 s. If a full cycle does not fit, continue in a separately labeled capture. Later repeat horizontal independently and, if needed, other operating modes within approved scope.

The updated offline helper reports changed data offsets relative to the preceding complete ordinary status with the same observed identity, without printing unknown field values. This helps detect a position field different from group 8. A no-change result in ordinary LAN data is also evidence of a possible visibility limitation; fixed-position control cannot be invented if the device does not expose it. Vertical on/off remains the initial approved feature if actually verified; exact angles and horizontal features are conditional/deferred, not automatically promised for 0.1.0.
