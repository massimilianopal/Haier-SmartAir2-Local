# Haier SmartAir2 Local

Fully local Home Assistant integration for legacy Haier SmartAir2 air conditioners. No cloud, no account, no hardware modifications.

**Status: pre-alpha — offline protocol/client and simulator-only Home Assistant adapter implemented and CI-verified on Home Assistant 2026.11.3; physical hardware validation pending. No production installation or release.**

The goal is to communicate directly with compatible original factory Wi-Fi modules over the LAN (TCP port 56800), with robust recovery from lost connections, validated protocol frames and device-confirmed state. The project is unofficial and is not affiliated with or endorsed by Haier.

## Scope

The first target is the plaintext, word-based SmartAir2 dialect observed on the Haier Nebula AS15NS1HRA-WF with original WN4616A / 0011800292B (KZW-W001) module. That configuration has worked with an existing third-party integration; compatibility with **this** project is not yet established.

- Home Assistant domain: `haier_smartair2_local`
- Planned initial version: `0.1.0` (experimental)
- Intended distribution: HACS custom repository, after validation and explicit release approval
- Not in initial scope: hOn, Haismart/U+, SmartHQ, cloud authentication, encrypted LAN variants, serial/UART or hardware/firmware modifications

## Project documents

| Document | Purpose |
| --- | --- |
| [Phase 0 research report (Italian)](docs/research/phase-0-it.md) | Comparative source audit, protocol evidence and incident investigation |
| [Architecture and 0.1.0 scope](docs/architecture.md) | Approved design baseline, reliability and control semantics; validation pending |
| [Protocol evidence](docs/protocol.md) | Known wire format and open validation questions |
| [Conservative protocol contract](docs/protocol-contract.md) | Phase 1 decoding, transaction and safety constraints |
| [Licensing and provenance](docs/licensing.md) | Pinned license audit, independent implementation, MIT license |
| [Hardware compatibility](docs/compatibility.md) | Evidence levels and target devices |
| [Implementation status](docs/implementation-status.md) | Offline client and HA adapter verification, pending gates |
| [Testing and rollback plan](docs/test-plan.md) | Acceptance criteria, simulator and hardware validation |
| [Roadmap](ROADMAP.md) | Phases, gates and release boundaries |
| [Contributing](CONTRIBUTING.md) | Development and evidence conventions |
| [Security](SECURITY.md) | Safe development, diagnostics and disclosure |
| [Changelog](CHANGELOG.md) | Unreleased project changes |

## Credits and licensing

Research draws on [bstuff/haier-ac-remote](https://github.com/bstuff/haier-ac-remote), [ddnlv/haier-kzw-w002-local](https://github.com/ddnlv/haier-kzw-w002-local), [bwitosze/haier-smartair2-cloud-for-homeassistant](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant) and [paveldn/HaierProtocol](https://github.com/paveldn/HaierProtocol). The research report pins relevant revisions and distinguishes evidence from proposed work.

Original project code is licensed under [MIT](LICENSE). See [research credits](THIRD_PARTY_NOTICES.md) and [licensing audit](docs/licensing.md); no upstream implementation has been copied. Repository visibility and release remain separate owner decisions.

No installation instructions are provided until an experimental build has passed its test gates.

The adapter is read-only and refuses all non-loopback endpoints until hardware verification is separately approved. The reference HA version is 2026.11.3 (CPython 3.14.10 in CI).
