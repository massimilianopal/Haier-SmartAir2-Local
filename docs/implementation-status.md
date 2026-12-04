# Phase 2 — offline protocol and HA adapter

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

Added `custom_components/haier_smartair2_local` manifest, config/reconfigure flow, typed runtime data, push coordinator, read-only climate, diagnostics and EN/IT translations. The adapter rejects non-loopback endpoints before connecting, including direct entry setup. A host/MAC lease prevents concurrent sessions and reconfiguration releases the former session before probing a new address. All setters are disabled. The exact Core and official pytest plugin are pinned to 2026.11.3, Python 3.14.10; CI runs simulator tests, lint, type checks, independent protocol coverage and hassfest. The reference-version adapter and protocol CI results are recorded below; HACS distribution remains a later gate. No production changes or real hardware tests.

## Verified second increment

- Code commit [3e454e3](https://github.com/massimilianopal/Haier-SmartAir2-Local/commit/3e454e3cde96951776142504d5216509f88fc152). Independent tests: [run 46742545610](https://github.com/massimilianopal/Haier-SmartAir2-Local/actions/runs/46742545610), 46 tests each on Python 3.12 and 3.14.10; local Python 3.12.16 also passed with warnings as errors and asyncio debug. Six added tests cover invalid timing/endpoints, diagnostic metadata and idempotence, connection deadline classification, unrecognized initial profile, stale session rejection before transmission, and malformed request/direction handling.
- Home Assistant: [run 46742545210](https://github.com/massimilianopal/Haier-SmartAir2-Local/actions/runs/46742545210), 16 tests against HA Core/pytest-homeassistant 2026.11.3, Python 3.14.10. Tested explicit profile and physical-address gate, read-only valid/invalid identity probe, duplicate identity and address, IR-like push, unavailable/reconnect, safe reconfigure/rollback, no mutation TX, diagnostics, unload and task cleanup.
- Coverage.py with branch measurement: total combined statement/branch metric **93%** (client 91%, framing 98%, codec 100%), above configured 90% threshold. Ruff lint and formatting and mypy (13 source files) passed; official hassfest passed (pinned action wrapper using rolling upstream image). HA tests report five upstream deprecation warnings (Home Assistant HTTP server and backoff library), not failures in our adapter. Package versions are pinned for the reference CI; transitive dependencies resolve at installation.
- Fixed connection-timeout diagnostic classification because Python TimeoutError is a subclass of OSError. Ruff formatting was applied with AST equivalence verification before the functional fix. Verified all 28 source/test/config file blob hashes match the local files.

## Remaining gates

These results validate the offline/reference simulator stage, not an actual appliance or all future command paths. HACS publication validation and brand assets remain deferred until distribution approval. Hardware gate [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5) remains open: separately approve a bounded read-only test window with backed-up current installation and the old integration disabled; subsequently validate the individual write candidates and safety invariants and run resource/stability/rollback checks. The non-loopback guard and disabled setters remain in place. No normal group write path, public release, or production installation.


## Dev.7 fan trial

Dev.6 hardware endpoint validation: owner confirmed 25→30→16→23 °C with exactly one group write each, matching correlated replies and independent readback. Only offset 35 changed in each command response. No lost TCP bytes or checksum failures; dynamic bit 0x10 remains telemetry. See private hardware issue #5 for sanitized detailed evidence.

Dev.7 adds distinct fan consent; requires the existing power and extended-temperature trials. On HEAT/ON/both oscillations, known fan, setpoint 16–30, ordinary known flags and zero extra words only, construct a fixed-mask group command with the current preflight setpoint and requested fan 0/1/2/3. Recheck preflight immediately before write; confirm correlated reply and independent readback. Never copy dynamic bit 0x10, retry or allow concurrent mutations. Existing temperature and power gates are unchanged: restore medium to adjust temperature; high/auto inhibit HA power control (use remote if needed). No physical fan write validation yet; simulator tests only. Separate preview distribution after successful CI.


## Dev.8 combined controls trial

Dev.7 owner capture confirmed HIGH/AUTO/LOW/MEDIUM, one group command per speed and independently confirmed replies. Only offset 25 changed in each command response, setpoint and swing bits preserved. Owner observed HA hiding the temperature controls with non-Medium fan; intended earlier safety gate. Physical RPM/airflow remains unverified.

Dev.8 adds separate combined-control consent (requires existing power, extended-temperature and fan opt-ins). Temperature writes use the fresh live preflight fan instead of forcing Medium, verify it in the correlated reply and independent readback, and do not replay. Dedicated ON/OFF extends to High/Auto only for the strict known HEAT/both-swing reference profile with zero extra words; checks retained settings including word11. Existing old-consent gates remain unchanged, no commands on setup or reconnect, no new operating modes or vane commands. Temperature and fan setters remain unavailable while off or outside the known profile. New combination write paths require owner hardware validation. See private hardware issue #5 for sanitized detailed results.


## Dev.9 oscillation-mask trial

Dev.8 reference hardware: all four fan/temperature combinations and High OFF/ON independently confirmed. Owner noted uncertainty about actual High airflow in HEAT; settings/readback are not RPM telemetry. Compare IR versus HA High with matched setpoint/mode after warm airflow stabilizes. Do not claim physical fan-speed behavior established.

Dev.9 adds distinct oscillation trial permission requiring all preceding permissions. Four known status masks only: off 0, vertical 1, horizontal 2, both 3. Fresh preflight, one group write retaining known HEAT/ON/current setpoint and fan, strict flags and zero extra words, correlated reply and independent readback. The same opt-in allows temperature/fan and power to retain the observed oscillation mask in all four states; check mask before and after each write. No claims to exact fixed vane positions (not represented by these bits and may change). No COOL or other modes, no automatic or replayed writes. Physical swing writes and preservation of actual orientation/motion remain experimental. Without new consent all previous capability restrictions remain. See private hardware issue #5 for sanitized detailed results.


## Dev.10 operating-mode trial

Dev.9 hardware: all four swing masks and physical vane movement confirmed; representative non-both temperature/fan writes retain swing and user confirmed operation. High airflow also observed in HEAT at increased demand (not RPM telemetry). IR discovery: COOL=1, DRY=4, SMART=0; DRY selection changed fan/target, SMART from DRY at 24 °C/Auto/off changed only mode word. Manufacturer manual 0010580715 and remote photos establish SMART semantics (HA Auto); no FAN-only activation confirmed.

Dev.10 explicitly opt-in mode-only trial, requires all prior consents. Only HEAT/COOL/DRY/SMART, exact common profile 24 °C/Auto fan/no oscillation/ON with recognized flags and zero extra words. One fixed group mask alters mode while enforcing full retained tuple, preflight, correlated and independently confirmed readback; reject changed mode between preflight and write, never replay. Dedicated ON/OFF may retain this exact recognized tuple in non-HEAT modes; while OFF only resume remembered mode, never implicitly combine power and mode. Previous HEAT controls remain unchanged; temperature/fan/swing outside HEAT, FAN-only and fixed vane position writes remain disabled. No physical mode write validation yet. See private hardware issue #5.


## Dev.11 COOL/DRY target-temperature trial

Dev.10 reference hardware: owner confirmed SMART → DRY → COOL → SMART at 24 °C/Auto fan/swing off/ON; only mode word (offset 23) changed in each correlated reply. Valid checksums, matching sequence and independent readback for all three changes. The other operating-mode and non-HEAT power tests are deferred.

Dev.11 adds explicit opt-in for integer 16–30 °C setpoint control in COOL and DRY, powered on, with recognized mode/fan/oscillation and bounded setpoint, only known power flags, and zero extra words. One fixed-mask command retains the current mode, fan and swing bits; fresh preflight, correlated reply, independent readback and no replay. Mode mismatches during preflight or responses fail closed. Dedicated power may retain the newly supported COOL/DRY tuple. With Auto fan and oscillations off, switching between HEAT/COOL/DRY may retain their current 16–30 °C setpoint; SMART transitions still require the original 24 °C common profile. No extension of fan or swing setters outside HEAT, SMART target setting, Fan Only, fixed vane positions or combined mode/target writes. Non-HEAT control remains experimental and physical validation is deferred at owner's request. The COOL range was confirmed on the reference remote; DRY range is a bounded candidate pending reference hardware confirmation. Simulator regression and HA adapter tests cover the added gates. See private hardware issue #5.

## 0.1.0-dev.12 — expanded mode and non-heat controls (hardware pending)

- Explicit opt-in after the previous trial gates. From OFF, offer all four recognized HVAC modes. Selecting the remembered mode uses dedicated ON; selecting a different mode sends a single group SET with the new mode and power=1, preserving the recognized target, fan and swing. No preliminary ON in the wrong mode. Online changes also preserve the recognized settings.
- Offer fan and swing controls in COOL/DRY, in addition to the existing 16–30 °C target pilot. SMART accessories and parameter changes while OFF remain disabled. Do not assume DRY accepts every fan or swing setting; actual appliance normalization/rejection remains a hardware question.
- Require validated fresh state before writes, correlated reply and independent status readback, unchanged other requested settings, no blind write replay. Unknown profiles or concurrent stale state remain blocked.
- Offline: 115 independent tests passed, 95% protocol coverage. Expanded group ON from OFF and COOL/DRY accessory writes are simulator-verified only until physical captures are collected. Next: short appliance tests, then official smartphone app command capture (if reachable), then consolidate documented supported scope and release.

## 0.1.0 reference-profile release

On 2026-12-04, four concise owner hardware captures confirmed direct OFF→COOL, COOL target and fan/swing settings, COOL→DRY preserving settings, DRY temperature (23–25 °C), fan and swing, DRY→SMART preserving 25 °C/High/both, dedicated SMART OFF and ON, SMART→HEAT, and HEAT target restoration. The correlated responses and independent queries confirmed each requested change; no TCP gaps/drops were reported. Scope remains the single reference AS15NS1HRA-WF/KZW-W001 ordinary word profile, not all SmartAir2 products. No measured motor speed or compressor behavior is inferred from state packets. DRY and COOL full range endpoints have not been independently hardware-tested in this version. No SMART accessory writes, Fan Only, fixed vane positions or extra functions; no parameter writes while OFF. Unknown profile/flags remain blocked. Official iOS app login succeeds but status is intermittent and writes fail on Wi-Fi with Home Assistant both active and disabled, and on 4G with HA disabled. No useful app command traffic was observed in the available gateway captures; cloud failure, routing/capture visibility and device connectivity are not conclusively distinguished. Defer app analysis. No app/cloud dependency for this local integration.

Release consolidation changes configuration presentation only: one explicit Enable controls checkbox plus local connection acknowledgement, read-only by default. Persisted staged consent flags remain backward compatible; no implicit grant expansion, no automatic writes at setup or upgrade, and unchanged command encoding, preflight, correlation, readback and retry policy. A user explicitly enabling the unified permission authorizes the tested expanded controls. Preserve identity and config-entry identifiers; previously all-enabled dev.12 entries continue to work after update. Regression: 115 standalone tests, 95% protocol coverage; HA tests specifically cover legacy consent preservation, read-only/default setup and unified opt-in/revocation.


### Official app follow-up

App target writes succeeded when the phone joined the appliance's VLAN. With phone and appliance on different APs on that same VLAN, a capture confirmed three UDP 7083 unicast discovery responses (309-byte payload) followed by ARP and a direct TCP 56800 handshake. Prior capture showed 77-byte UDP 7083 broadcast requests. No TCP payload visible, so exact group write format is not yet confirmed. No new runtime behavior or release version.


A switch-port-mirrored capture subsequently covered the complete observed TCP application stream. The official app sent two checksum-valid 2714/4D5F type-01 group writes (37-byte inner frames, HEAT, fan=2, swing=0, power on, target 24 then 23 °C). Each was followed by checksum-valid 2715/6D01 type-02 and type-06 statuses reporting the matching target and retained settings. This independently confirms the ordinary group-write format and observed state semantics for this tested case; full byte-for-byte equality of reserved fields and sequence correlation was not inspected by the summary. Additional observed messages: 91-byte 2714/type-73 requests, 99-byte 2715/type-04 or type-74 reports with opcode 0F5A, and 64/68-byte messages with markers 5DF2/5DF3 (possible keepalive, unverified). UDP 7083 broadcast requests (77 bytes) and unicast responses (309 bytes) were not parsed as JSON. Discovery field layout and additional TCP semantics remain open. No runtime change.
