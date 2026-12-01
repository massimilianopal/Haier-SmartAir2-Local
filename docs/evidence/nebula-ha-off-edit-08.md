# Nebula observation 08 — attempted off-state temperature edit

Date: 2026-12-01. Owner-operated existing patched HA integration. Owner attempted the planned setpoint edit from 23 to 24 °C while the appliance was off; the displayed value returned to 23 °C, the appliance remained off, and the optional explicit ON was skipped.

The original 150-second passive capture survived the HA restart although the temporary analysis script did not. The owner recreated the latest offline helper under a persistent shared directory and obtained the sanitized summary of the original capture.

## Wire evidence

- 90 packets, 30 payload-bearing packets, zero detected TCP gaps, one observed TCP flow and 30 complete candidate frames.
- All 30 wire frames valid, all received identifiers matched the observed session.
- Ten TX requests, **all** type 01 / 4D01, inner length 13, flags 00, additive checksum 59. Each received the established same-sequence type 02 / 6D01 status and sequence-zero type 06 report; paired data equal.
- No 4D02, 4D03, 4D5F or any other observed mutation request. No new transport client. All status data remain identical: ambient word 17; byte 15 = 40; mode 2 (HEAT); fan 1 (MEDIUM); airflow word 0001; flags9/10 zero; setpoint 23 °C; power off.
- Request intervals about 15 s, type 02 turnaround 377.6–593.3 ms, subsequent type 06 delay 50.0–58.4 ms. No unsolicited extra frame or recorded state transition in the capture.

## Conclusion

The recovered capture corroborates the owner-reported UI reversion and the pinned adapter source (parameter edits update local fields but skip sending while power is false). In this observation the attempted change was never sent to the appliance; the appliance's actual setting stayed 23 °C. This is **not** evidence that the underlying LAN protocol cannot edit settings while off; no such group write was sent or tested.

For the initial design, reject off-state parameter edits with a clear error unless separately validated, never implement optimistic local staging, and never implicitly turn on. Do not send an exploratory off-state group write merely to reproduce the observation. Observe dedicated ON through existing HA during an intended ordinary heating session; it is still pending.
