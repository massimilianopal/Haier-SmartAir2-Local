# Test plan and release gates

> Historical design/test baseline (2026-12-01). For the current release scope, physical results and remaining limitations, see [implementation status](implementation-status.md) and [roadmap](../ROADMAP.md).

**Status: Phase 2 offline implementation and reference HA simulator CI passed (2026-12-01).** See the [Phase 0 report](research/phase-0-it.md) for the earlier bounded listener regression reproduction and observed production incident.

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

## Specific acceptance thresholds (design targets, not measured results)

| Area | Mandatory check |
| --- | --- |
| Framing | All split points of representative 93/117-byte envelopes+inners; multiple coalesced frames; bad marker, lengths, checksum, identity, unsupported flags, type and opcode, unknown enums, bounded malformed input |
| Sequence and push | 256+ serialized queries crossing wrap, wrong seq, unexpected 02, duplicate/unpaired 06, stale generation, late response after deadline, simulated IR while a request is pending; only matched 02 with correct postcondition completes a mutation |
| Faults | Refusal, EOF, RST, silence, timeout, malformed flood, cancellation, reconnect; after EOF/RST no additional recv/retry on closed stream; at most one connect attempt in flight and every new failed attempt separated by scheduled backoff |
| Busy loop | Deterministic fake-clock test of 60 s offline for EOF and RST separately; cap attempt count according to configured backoff/jitter (provisional minimum retry delay 1 s, so no more than 61 including first attempt per 60 simulated s; actual increasing backoff should be much lower). No immediate retries on EOF; event-loop sentinel continues to run; repeat 20 unload/reload or partial setup/cancel cycles, no leaked client-owned task/socket/future |
| Write safety | Zero mutation TX during startup, sync, reconnect, off-state edit or unvalidated capability; no command replay after uncertain write; concurrent poll and user jobs serialized; group candidate tests simulator-only until hardware gate #5. Verify preservation of unrelated oscillator bit, no blind telemetry/reserved echo and no optimistic state |
| Availability | On transport loss mark unavailable; silent connection becomes stale within configured 45 s freshness policy (subject to bounded scheduling tolerance); recover only after validated sync. No global restart required |
| Privacy | Diagnostics/log/fixture tests using synthetic IDs ensure no private identifiers/raw frames are included; log rate limiting; no network calls outside the configured appliance address |

CI design: ruff check and format, static type checker (mypy), pytest + pytest-asyncio, branch-aware coverage (coverage.py combined statement/branch metric) of protocol/session lifecycle target **>= 90%**, with all mandatory safety cases passing independently of percentage. HA adapter tests with official version-matched `pytest-homeassistant==2026.11.3` and exact Core/Python versions; hassfest validation during adapter CI and HACS validation before distribution, no release deployment job. Pin dependency/action revisions, read-only permissions for ordinary CI and no production credentials. Test standalone library without HA and HA adapter in a separately pinned environment. No passing status is claimed before tests run.

## Home Assistant compatibility policy

Owner confirmed installed HA Core **2026.11.3** on 2026-12-01. Initial HA minimum/reference is 2026.11.3; its official [pyproject](https://github.com/home-assistant/core/blob/2026.11.3/pyproject.toml) requires Python >=3.14.2, and [.python-version](https://github.com/home-assistant/core/blob/2026.11.3/.python-version) pins 3.14.10. The [builder workflow](https://github.com/home-assistant/core/blob/2026.11.3/.github/workflows/builder.yml) states that pin matches the base image. Thus target Python 3.14.10 in CI; the local installed interpreter has not been independently queried (the user's terminal add-on is not Core). Native temperature API, runtime_data and push coordinator are present in tagged Core sources. Adapter dependencies are pinned in `requirements-test-ha.txt`; widen advertised support only after version-specific tests. Standalone development tests may additionally run under the available dev interpreter, explicitly labeled; this does not establish HA compatibility. Use the modern native climate temperature API, typed config entry runtime data, a push coordinator without duplicate polling, stable device identity, async cleanup and explicit availability.

References checked 2026-12-01: [climate](https://contributors.home-assistant.io/core/entities/climate/), [config entries](https://contributors.home-assistant.io/core/integrations/config-entries/), [fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/), [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/). Package one integration directory with runtime files inside it, required manifest metadata and original/non-vendor brand asset; no public distribution pending separate approval.

No configuration change required. The user authorized continuing with offline implementation following the described plan. The exact physical validation window and consent remain separate, after CI and backup readiness (#5).

## Real hardware validation and rollback

Only after design approval and automated checks, in an explicitly agreed local test window:

1. Record installed HA Core version, device identity/firmware locally, previous entity IDs and automation dependencies. Back up existing integration and HA config. Keep the working patched integration available for rollback.
2. Disable the existing integration before connecting a test client to the same AC. Do not operate two clients on the same single-session module. Avoid changing production HA or network rules without consent.
3. Follow [hardware verification #5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5): first read-only sync/IR, then owner-approved dedicated power operations, then separate reviewed one-field group candidate writes with confirmed-state invariants and readback. Validate power, temperatures, modes, fan, swing and IR sync against actual panel/remote; block off-state edits and unsupported features. Stop on any unintended setting change. Do not enable group setters until the gate is satisfied; check zero mutation replay on reconnect.
4. Simulate controlled LAN interruption, EOF/RST and sustained silence. Observe availability, recovery, latency and state resync without a HA restart.
5. Record a 30-minute comparable idle baseline with the patched adapter (same apps/workload), then the candidate under comparable idle conditions, using repeatable 30–60 s samples of HA Core CPU, memory, load and relevant logs; capture before/during/after a controlled fault. Provisional acceptance: no sustained reconnect-associated CPU surge (investigate sustained >5 percentage-point median Core CPU increase in equivalent idle windows), no monotonic memory/task growth across reconnects, and recovery without HA restart. CPU tolerance is an engineering proposal, not a measured limit; workload differences require repeat measurement. Observe 48–72 hours initially and seven days before recommending stable use. Secure logs locally; document sanitized aggregates.
6. If any unsafe command, persistent instability or resource leak occurs, stop/unload new integration, confirm cleanup, restore previous known-good patched integration and re-enable; remove temporary network rules and restore automations if necessary.

No public release or production installation before explicit approval and license clearance.
