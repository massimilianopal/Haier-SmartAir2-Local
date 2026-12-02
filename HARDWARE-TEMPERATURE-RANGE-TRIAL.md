# Extended hardware temperature trial (dev.6, not a release)

## Evidence and scope

The owner verified isolated 23→24 and 24→23 °C writes using dev.5 on the
reference AS15NS1HRA-WF/KZW-W001 profile: one group command in each capture,
matched response after 497.5 ms and 490.4 ms respectively, independent
readback, only inner status data byte 35 changed immediately, and both
physical oscillations continued. The owner also confirmed the IR remote
permits 16–30 °C in HEAT and COOL. This supports a candidate extension of
the existing HEAT temperature range; it does not validate network writes
at every temperature or authorize COOL writes.

The group request retains the fixed mode 0002, fan 0001, swing 0003,
flags9 0001, flags10 0000, word11 0000. Only target word (temperature
minus 16, 0000–000e) varies. Expected checksums D6–E4. No telemetry or
dynamic status bit is copied. The same fresh same-session preflight,
correlated result, independent readback, shared mutation lock, no replay
and no automatic writes remain. Off, non-HEAT, different fan, different
swing settings, unrecognized flags or word11, noninteger or out-of-range
setpoint are rejected. No new power, fan, mode or swing command is added.

## Installation and opt-in

Separate branch based on dev.5 final validated commit. Prior LAN and
dedicated power authorization are unchanged. The old 23–24 °C opt-in
does not authorize the expanded range: use Reconfigure with all three
confirmations, including the new `confirm_extended_temperature_trial`.
Keep the legacy integration disabled and unloaded. Back up dev.5 before
replacing the component; do not delete the HA config entry. After restart,
check min_temp=16, max_temp=30, target_temp_step=1. Temperature editing is
available only with the same validated profile while powered on.

## Physical validation

Start with normal HEAT operation, medium fan, both oscillation settings on.
Test one new, nearby setpoint (23→25 °C) in isolation; confirm one 4D5F
with target 0009 and checksum DF, matched response and independent readback,
unchanged settings and physical behavior. A later separate test can validate
the endpoints and return to the desired comfortable setpoint. Heating demand
can change when room temperature reaches the target; vane motion during
thermostatic pauses is not implied by reported oscillation bits.
If any result is uncertain or unintended, stop and inspect before continuing;
no automatic corrective write. Do not attach automations until hardware tests
are complete. Simulator tests exercise all 15 encoded temperatures, endpoint
writes, invalid values and unchanged safety guardrails.
