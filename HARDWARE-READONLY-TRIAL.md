# Dedicated hardware read-only trial (not a release)

This temporary branch is for the owner's approved local trial only. Main remains simulator-only. No publishing or HACS update/install. Version 0.1.0-dev.3 is not a public release.

- Backup existing patched `haier_kzw_w002` directory and HA settings. Keep the existing entry and disable it (do not delete). Confirm no ongoing old TCP session before connecting.
- Install only `custom_components/haier_smartair2_local` from the exact tested commit, as a separate domain. Do not copy over `haier_kzw_w002`. Restart HA Core to load new source if needed; verify old integration stays disabled.
- Use explicit private IPv4 address, module MAC, reference profile, distinct trial name and acknowledgement in the new config flow. No discovery, no cloud, no public IP, no command write features. The branch refuses setup/probe if any legacy config entry is not disabled and unloaded.
- Verify initial reported power, ambient and target temperature, fan/mode and oscillator bits; compare actual device and IR remote. Keep the original app idle. Capture sanitized local summaries using the established tool and filter TCP 56800. Only 4D01 requests may appear from our integration, plus expected 6D01 responses/push and the observed unsolicited 04/0F5A auxiliary report. No physical commands implemented; do not test HA controls beyond rejection.
- Stop at any unexpected behavior. Disable the trial entry before re-enabling the old entry. Verify no remaining new sessions/tasks, then restore old control; if needed remove only the trial directory after disabling it and restart HA. Never connect both clients at once.
- Document sanitized results in issue #5. Do not post PCAPs, device/network identifiers or credentials to GitHub. Separately approve dedicated power tests and group-write mask review later.

The automated tests use loopback and mocks only. A successful CI run is not proof of hardware compatibility.

## 2026-12-01 — startup report compatibility (dev.2)

On the physical reference module, a read-only diagnostic socket received a valid
unsolicited sequence-zero type 04/opcode 0F5A, 19-byte inner report, followed by
a valid sequence-zero type 06/6D01, 37-byte push before sending any query.
The report's six data bytes were zero; their semantics remain unverified. A
subsequent 4D01 query (sequence 1) received matching type 02/6D01 and a type 06
push. A repeated query was unnecessary. The dev.1 decoder rejected the initial
19-byte frame, causing the probe to reconnect instead of consuming status.

The dev.2 decoder admits only this response class, with unchanged marker, identity,
length, flags, sequence-width and checksum validation, plus sequence zero and the
exact type/opcode/length combination. The client counts the auxiliary report,
never treats it as climate state, never refreshes state freshness or fulfills a
pending transaction from it, and continues reading. Unknown/malformed frames
remain fatal. No physical control operations are enabled. Acceptance on the
physical HA integration remains to be demonstrated.

## 2026-12-02 — keepalive independent of push freshness (dev.3)

dev.2 configured successfully on the physical reference appliance. IR power,
target and all four fan levels were reflected in HA. During the fan cycle the
module initiated a graceful TCP FIN, roughly 62 seconds after the last query,
despite sending multiple valid unsolicited statuses. The client automatically
reconnected (new SYN ~1.13 s after FIN) and handled the startup report correctly.
The cause of the FIN is not established; an inbound-idle policy is a plausible
explanation.

Previously, incoming status pushed the next query deadline forward. dev.3
separates outgoing heartbeat (15 seconds from last TX in the default profile)
from state freshness (45 seconds from last valid climate status). Push still
updates state immediately but cannot postpone the heartbeat or acknowledge its
correlated response. All traffic remains read-only. Diagnostic metadata adds
last_tx_age_seconds for the current session, not raw packet or identity data.
An idle-closing loopback simulator with frequent pushes reproduced the issue
before the fix; regression tests also require a query timeout if only pushes
arrive. Physical confirmation still requires a sustained capture showing
periodic TX despite ongoing pushes and no unexpected connection drop.
