# Dedicated hardware temperature trial (dev.5, not a release)

dev.4 verified isolated 4D02/4D03 with correlated replies and independent
readback, no setting change. Owner's expanded offline summaries: mode 0002,
fan 0001, swing 0003, flags9 0000/0001/0010/0011, flags10 0000, word11 0000,
target 0007. The earlier legacy 4D5F observation changed target and
inadvertently cleared the horizontal swing bit. Static source review and
physical read observations support a narrowly scoped candidate, not a complete
write-mask certification.

Separate branch; new opt-in in Reconfigure, default off. Prior power-only
authorization remains valid but does not permit group writes. Enable all
three confirmations to test manually. No writes on setup, recovery or
reconfiguration. Keep the legacy integration disabled and unloaded.
Only recognized ON/HEAT/MEDIUM, both oscillators enabled, current 23–24 °C,
flags9 only 0x0001/0x0011, flags10 zero, word11 zero. Other states reject
without a group write. No off-state temperature edit or implicit power-on.
No fan, mode, swing or advanced-feature controls. Do not attach automations.

Exact candidate inner frame for 23→24:
```
ff ff 22 00 00 00 00 00 00 01 4d 5f
00 00 00 00 00 00 00 00 00 00
00 02 00 01 00 03 00 01 00 00 00 00 00 08 de
```
For 24→23 last two bytes 07 dd (preceding high setpoint byte 00).
Only the fixed known profile is encoded. Never copy ambient or opaque words,
never write dynamic flag 0x10. The zeros in unused fields reproduce the
previously observed group template; group behavior still requires live evidence.
The shared mutation lock rejects concurrent deliberate power/temperature
commands. Current same-session preflight, correlated group response, and
independent readback verify target and retained settings. A failure is not
automatically retried or rolled back; inspect physical state and stop.
Status does not establish exact vane angle or actual movement.

Test by first turning on at 23 °C with both oscillation settings retained;
allow normal startup, verify physical motion, then separately capture
23→24 °C via HA once. No other changes. Confirm group sent once and only
setpoint in known writable settings changed; dynamic telemetry may change.
If any setting differs or the device behaves unexpectedly, disable this
trial, preserve the capture, and do not send a corrective group command.
Only after a successful test assess the reverse direction. Both other branches
and main remain unchanged; tests use synthetic loopback only.
