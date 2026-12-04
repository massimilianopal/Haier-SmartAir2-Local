# Roadmap

## 0.1.0 — reference-profile release

- [x] Source analysis, protocol design, license/provenance.
- [x] Independent protocol/client and Home Assistant adapter; simulator, CI, translations and redacted diagnostics.
- [x] Reference appliance read-only, ON/OFF, HEAT temperature range/fan/swing, mode changes, representative COOL/DRY accessories, SMART power and direct mode selection from OFF.
- [x] Simplified control permission; preserve existing entry identity and prior permissions.
- [x] Marketplace distribution via the public Preview repository (historical).

## Distribution consolidation

- [x] Copy the passive diagnostic helper into the reference repository; canonical installation and documentation links.
- [x] Publish the canonical repository and [release 0.1.0](https://github.com/massimilianopal/Haier-SmartAir2-Local/releases/tag/0.1.0), matching the manifest.
- [x] Owner backed up Home Assistant, migrated to the canonical Marketplace repository and retired Preview (2026-12-04). One repository is the source of truth for future releases.
- [ ] Optional: original brand assets and submission to the default Marketplace catalog (not needed for custom-repository installation).

## Priority 1 — stability and remaining core validation

- [ ] Observe long-running reliability, resource use, availability and automatic recovery on the reference appliance. Exercise reconnect and reload safely; ensure no unsolicited writes or replay.
- [ ] Confirm COOL/DRY temperature endpoints (16–30 °C are currently exposed; DRY 23–25 °C and representative COOL settings were tested) and additional combinations, including state synchronization from the physical remote.
- [ ] Investigate SMART temperature/fan/swing capabilities, Fan Only and parameter changes while OFF. Keep unsupported controls blocked until hardware evidence establishes semantics and safe write behavior.
- [ ] Investigate fixed vertical/horizontal vane positions separately from validated oscillation enable bits.
- [ ] Clarify ambient-temperature sentinel/low values, byte 15 and remaining flag semantics (including the changing status-only bit 0x10 in flags9); avoid guessing or writing unknown bits.

## Priority 2 — optional device features

Investigate only functions actually supported by the reference appliance or a separately validated profile. These are candidates, not promises of compatibility.

- [ ] 10 °C frost-protection heating.
- [ ] Healthy air / Health / ionizer or Purify: distinguish the actual hardware functions instead of treating all purification flags as equivalent.
- [ ] Quiet / Turbo (where available on the appliance).
- [ ] Timer: determine device scheduling capabilities and whether a native timer adds value beyond HA automations.
- [ ] Sleep / night curve.
- [ ] AC self-test / diagnostic status.
- [ ] Filter status and applicable maintenance/reset behavior.
- [ ] Other optional features only if advertised and demonstrated: display, energy-saving, self-cleaning and fresh-air functions.

## Priority 3 — discovery, protocol and broader compatibility

- [ ] Analyze sanitized official-app local traffic: UDP 7083 discovery (77-byte request / 309-byte response), identity/capability data and safe, read-only discovery. Direct TCP 56800 and the ordinary app 4D5F temperature writes with 6D01 responses are already confirmed on the reference device.
- [ ] Investigate additional observed TCP messages: 73/74 handshake/status classes, 0F5A and 5DF2/5DF3 (possible keepalive; purpose unverified).
- [ ] Evaluate automatic device discovery and configuration without credentials, without speculative writes, and without competing sessions.
- [ ] Validate other ordinary word-layout models, including KZW-W002 candidates, independently on real hardware. Record model/module, firmware, confirmed features and recovery behavior.
- [ ] Evaluate the separate byte/nibble layout (V3 / 6001 in upstream terminology), including compatible plaintext modules. Obtain representative read-only evidence and hardware before implementing a distinct codec/profile; neither a module name nor the app name proves compatibility. No automatic cloud/account, firmware or encrypted-protocol dependency.

### Research references (reviewed 2026-12-04)

- [bwitosze, 0.1.4, pinned revision 56e6695 / codec.py](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/codec.py): V2 word 10 bit 1 (Turbo; 0x0002), bit 2 (Quiet; 0x0004), and the separate V3 byte/nibble dialect using 6001. Word-layout health bit 3 in flags9 was already a candidate in Phase 0 research. These are upstream mappings, **not validated writes for our reference appliance**.
- [aalexcoding fork, 0.2.4, pinned revision a494d0a / v3_cloud.py](https://github.com/aalexcoding/haier-smartair2-cloud-for-homeassistant-leroy-machine/blob/a494d0a5cb3e25886034fa4df6618d4d9a277ee0/custom_components/haier_smartair2/v3_cloud.py) and [compatibility notes](https://github.com/aalexcoding/haier-smartair2-cloud-for-homeassistant-leroy-machine/blob/a494d0a5cb3e25886034fa4df6618d4d9a277ee0/COMPATIBILITY.md): V3 cloud attributes on MK-QTWIFI08 test hardware, including fan-only, both swing axes, Purify, and candidate attributes for 10-degree heating, display, filter, energy saving and self-cleaning. V3 cloud group writes preserve required attributes and confirm changes. At the reviewed revisions, its local.py and codec.py are byte-identical to bwitosze upstream. Cloud attribute names/values do not establish local word-layout offsets or support on the Nebula. Reference only; no upstream code or fixtures copied.

For each future feature: capture a known baseline, change one setting using the remote or original app, correlate status/readback and physical behavior, identify the exact writable mask, test preservation of unrelated settings and failure/reconnect cases, add synthetic regression tests, then enable the feature only for validated hardware. Do not share real identifiers, credentials or raw captures publicly. Maintain the local-only architecture and explicit control permission.

[Hardware evidence and results](docs/implementation-status.md) · [Compatibility](docs/compatibility.md) · [Protocol](docs/protocol.md) · [Phase 0 research](docs/research/phase-0-it.md) · [Historical issue #5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5)
