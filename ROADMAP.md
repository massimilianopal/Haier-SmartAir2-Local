# Roadmap

## 0.1.0 — reference-profile release

- [x] Source analysis, protocol design, license/provenance.
- [x] Independent protocol/client and Home Assistant adapter; simulator, CI, translations and redacted diagnostics.
- [x] Reference appliance read-only, ON/OFF, HEAT temperature range/fan/swing, mode changes, representative COOL/DRY accessories, SMART power and direct mode selection from OFF.
- [x] Simplified control permission; preserve existing entry identity and prior permissions.
- [x] Marketplace distribution via the public Preview repository.

## Next

- Long-running reliability and recovery observations on the reference appliance; verify COOL/DRY temperature endpoints and more combinations when appropriate.
- Add compatible models only with independent read/write evidence. No generic SmartAir2 support claim.
- Investigate SMART accessories, Fan Only, fixed vane positions and extra features only when evidence warrants. Official app commands could not be captured because they failed; defer app analysis without blocking local control.
- Discovery and additional dialects are separate scope decisions. No cloud/account or firmware dependency.

[Hardware evidence and results](docs/implementation-status.md) · [Issue #5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5)
