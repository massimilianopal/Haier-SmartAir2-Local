# Dedicated hardware ON/OFF trial (dev.4, not a release)

The read-only hardware trial established local state updates, IR power changes,
target temperature, fan levels and oscillation bits on the reference profile.
The final physical IR-off capture and HA attributes agree: off, retained heat,
23 °C, medium fan and both oscillation bits. Fixed vane positions are not decoded.

This branch is separate from main and hardware-readonly-test. Existing entries
remain read-only by default. Keep the legacy integration disabled and unloaded.
Reconfigure the already connected entry at the same address, confirm LAN access
and explicitly enable the experimental ON/OFF trial. Do not attach automations.
There is no write on startup, configuration, reconnect or refresh.

Only dedicated 4D02 (ON) and 4D03 (OFF) are enabled after opt-in. The guarded
profile is retained heat, medium/low fan, a recognized setpoint, known oscillation
bits and no unknown power/extra flags. A fresh correlated 4D01 query precedes
each operation and another verifies the result. Concurrent power trials are
rejected; writes are not replayed. The correlated response and readback must
agree with the original retained settings and requested power. The device may
nevertheless have acted on an unconfirmed command: inspect state, do not
automatically repeat. No 4D5F group writes, mode changes, temperature, fan or
swing controls. Oscillation bits are reported settings, not physical vane motion.

Test ON first with both oscillation settings retained; capture the wire summary
and verify physical behavior. Do not cycle rapidly. Only after ON is confirmed,
test OFF in a separate capture. Stop and revoke opt-in if anything differs.
Uncheck ON/OFF in reconfigure, or disable this entry to stop communication.
Do not post raw captures or device/network identifiers. Automated tests are
synthetic only and do not establish physical command compatibility.
