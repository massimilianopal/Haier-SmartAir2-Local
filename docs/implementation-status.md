# Phase 2 — offline protocol foundation

**2026-12-01 — first implementation increment.** Independent Python code, no Home Assistant runtime imports, no third-party implementation copied. This is not an installable HACS component or a hardware-tested release.

## Implemented

- Ordinary 80-byte LAN envelope and 13/37-byte inner framing, strict identity, direction, length, flags, type, opcode and additive checksum checks. Bounded TCP stream decoder accepts fragmentation and coalescing; corrupt input terminates the decoder/session rather than guessing a new boundary.
- Immutable decoded climate state, ordinary ambient guard (11–50, provisional), unknown enums/temperature represented as unknown, independent vertical/horizontal enable bits, power bit independent of dynamic flags. No byte 15 fallback or actuator-motion inference.
- Asyncio connection supervisor, single reader and serialized bounded transaction queue, sequence rollover, current-session correlation, push-only state updates, deadline/pacing, availability checks, close/reconnect with jittered bounded backoff, no mutation replay. EOF/RST retires the stream immediately.
- Pure query and dedicated ON/OFF candidate encoders; no group encoder or live 4D5F path. Default client is read-only. Explicit power candidate flag is restricted to literal loopback addresses for simulation and checks the retained HEAT/MEDIUM-or-LOW profile plus reported power and preserved settings. No appliance connects or power changes were performed.
- Synthetic data and independent fixture construction; loopback TCP simulator and injected EOF/reset faults. No real identifiers, capture bytes or device addresses in tests.

## Verified locally

Run from the root:

```bash
PYTHONASYNCIODEBUG=1 python -W error -m unittest discover -s tests -v
```

40 unittest test methods passed in the available **Python 3.12.16** development environment, with asyncio debug and warnings as errors. Includes every split point of representative 93/117-byte frames, coalescing, bad frames, checksum, unknown flags/identity/status, all four oscillator combinations, 256+ sequential requests including wrap, unsolicited push, mismatch, late response, cancellation, queue bounds, EOF and injected reset (exactly one read on failed streams), refusal/backoff, reconnect/no replay, 20 connected and 20 refused start/stop cycles, two-device isolation and callback failure isolation.

The loopback simulator generates protocol-compatible synthetic responses, not evidence that the physical appliance behaves the same way. An early test exposed interleaving of fragmented simulator emissions; fixed simulator per-connection send serialization. First CI (Python 3.14.10) found a race in the injected-fault test's assertion: stop may cancel the final newly created reader before it reads. Require exactly one read for completed fault sessions, zero or one for the final cancelled session, and add a deterministic 60-second virtual backoff regression for both EOF and reset (six attempts at logical seconds 0, 1, 3, 7, 15, 31; waits 1, 2, 4, 8, 16, 30; exactly one read per completed fault). Corrected suite passed locally and in [GitHub Actions run 46738716479](https://github.com/massimilianopal/Haier-SmartAir2-Local/actions/runs/46738716479) on Python 3.12 and reference CPython 3.14.10: both jobs completed successfully, 40 tests each.

## Pending after initial protocol increment

- GitHub Actions under reference Python **3.14.10** and independent dev Python passed on implementation commit `55da32a`. Full ruff/type/branch-coverage gates, comprehensive lifecycle/availability test matrix, HA adapter test dependencies and integration tests remain incomplete. No coverage percentage or HA compatibility claimed.
- HA adapter: config flow with explicit reference-profile and identity, coordinator/availability, climate read state, diagnostics and EN/IT translations; no unsupported setters. Manifest/HACS validation follows adapter implementation. No installation until separate approved validation.
- [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5): independently approved real hardware validation, dedicated commands, capability/range/mask proof; no normal runtime group write prior to validated safety. No raw traffic or live-device tests from the new client. No release or visibility change.

## Second implementation increment — Home Assistant adapter

Added `custom_components/haier_smartair2_local` manifest, config/reconfigure flow, typed runtime data, push coordinator, read-only climate, diagnostics and EN/IT translations. The adapter rejects non-loopback endpoints before connecting, including direct entry setup. A host/MAC lease prevents concurrent sessions and reconfiguration releases the former session before probing a new address. All setters are disabled. The exact Core and official pytest plugin are pinned to 2026.11.3, Python 3.14.10; CI runs simulator tests, lint, type checks, independent protocol coverage and hassfest. HA adapter results pending; HACS distribution remains a later gate. No production changes or real hardware tests.
