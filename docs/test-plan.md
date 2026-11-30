# Test plan and release gates

**Status: draft — to be approved in Phase 1.** No tests of the new integration have run yet. See the [Phase 0 report](research/phase-0-it.md) for the earlier bounded listener regression reproduction and observed production incident.

## Automated tests

Implement a standalone Python TCP simulator that understands the supported envelope and word codec, emits deterministic status and records sessions/transactions. Simulator fault injection should cover fragmentation at every split point, coalesced frames, malformed lengths/checksums/opcodes, corrupted headers, delays, late responses, unsolicited IR-like changes, refusal, EOF, reset, failed reconnect and prolonged silence.

| Area | Acceptance criterion |
| --- | --- |
| Framing / codec | Correct encoding and decoding of supported frames, strict lengths/checksum, no out-of-bounds accesses, bounded buffers and safe resync |
| Connection | One session per device, backoff capped with jitter, bounded deadlines, status sync before mutation, automatic recovery |
| Busy-loop regression | Repeated EOF and RST cannot cause immediate read retries or a spinning supervisor; test retry counts and task behavior during prolonged offline period |
| Commands | One in-flight transaction per device, pacing, typed errors, no replay after reconnect, no implied on for parameter edits, no false confirmation from unrelated response |
| Lifecycle | Start/stop/reload and partial setup failure, including cancel while connecting/backing off; all pending calls resolve or fail, zero orphaned tasks/sockets/listeners |
| Integration | Config flow, duplicate identity, reconfigure, runtime_data, native climate properties, translated errors, multiple devices, availability and redacted diagnostics |

Proposed CI: ruff lint/format, type checking, pytest and pytest-asyncio, pinned compatible HA tests, coverage target for protocol/lifecycle agreed during design, hassfest/HACS validation when component exists. No passing status is claimed before tests run.

## Real hardware validation and rollback

Only after design approval and automated checks, in an explicitly agreed local test window:

1. Record installed HA Core version, device identity/firmware locally, previous entity IDs and automation dependencies. Back up existing integration and HA config. Keep the working patched integration available for rollback.
2. Disable the existing integration before connecting a test client to the same AC. Do not operate two clients on the same single-session module. Avoid changing production HA or network rules without consent.
3. Validate power, temperatures, modes, fan, swing and IR sync against actual panel/remote. Validate off-state behavior and unsupported feature handling; check no command is sent automatically on reconnect.
4. Simulate controlled LAN interruption, EOF/RST and sustained silence. Observe availability, recovery, latency and state resync without a HA restart.
5. Compare CPU utilization, load, temperature, power consumption and memory against a comparable idle baseline. Observe 48–72 hours initially and seven days before recommending stable use; agree numerical tolerance from baseline.
6. If any unsafe command, persistent instability or resource leak occurs, stop/unload new integration, confirm cleanup, restore previous known-good patched integration and re-enable; remove temporary network rules and restore automations if necessary.

No public release or production installation before explicit approval and license clearance.
