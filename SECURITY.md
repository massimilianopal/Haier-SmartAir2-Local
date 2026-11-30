# Security

The project is pre-alpha and private during design. There is no supported release.

- SmartAir2 LAN transport is not assumed to provide authentication or encryption. Keep the AC port (56800) on a trusted network; do not expose it to the internet.
- Validate input, frames, lengths, checksums and state before applying changes. Never issue unknown mutating commands or replay old commands automatically after a disconnect.
- Redact MAC addresses, local IPs/hosts, device names, credentials and other personal details from diagnostics and logs. Share sanitized fixtures, not raw captures.
- Report concerns privately to the repository owner during development. A public vulnerability-reporting workflow will be defined before public distribution; do not post sensitive details in public issues.
