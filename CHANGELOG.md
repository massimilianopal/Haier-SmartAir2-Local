# Changelog

## Unreleased — design and offline implementation

- Established the project name Haier SmartAir2 Local and domain `haier_smartair2_local`.
- Archived the Phase 0 comparative technical report.
- Drafted the initial architecture, scope, protocol evidence, test and rollback plan, compatibility matrix and roadmap.
- Approved the architecture and initial v0.1.0 scope (2026-11-30, issue #1): internal asyncio client, supervised reconnection, confirmed state, essential climate features and no implicit power-on or mutation replay. Protocol, license and test design gates were subsequently resolved on 2026-12-01.

- Added independent ordinary framing/word codec and supervised asyncio client; 40 offline tests pass locally (Python 3.12.16). Power candidates limited to loopback tests, no group write. MIT and Core 2026.11.3 reference confirmed; no release.
- Added deterministic EOF/reset 60-second virtual backoff regression and fixed cancelled-reader test assertion following the first Python 3.14 CI run.

- Implemented simulator-only HA configuration/reconfiguration, push coordinator, read-only climate, stable identity, redacted diagnostics and EN/IT translations; pinned reference-version CI.

- Added six independent regression tests, corrected connect-timeout classification (TimeoutError is an OSError subclass), and enforced Ruff formatting, lint, mypy and 90% branch-aware coverage. 46 independent tests on both Python versions, 16 HA adapter tests, 93% branch-aware protocol coverage, hassfest passed.

No production installation or released version; physical hardware and HACS distribution validation pending.
