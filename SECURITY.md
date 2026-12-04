# Security

Version 0.1.0 supports the reference plaintext LAN profile only; no broad compatibility or security certification.

- SmartAir2 LAN transport is not assumed to provide authentication or encryption. Keep the AC port (56800) on a trusted network; do not expose it to the internet.
- Validate input, frames, lengths, checksums and state before applying changes. Never issue unknown mutating commands or replay old commands automatically after a disconnect.
- Redact MAC addresses, local IPs/hosts, device names, credentials and other personal details from diagnostics and logs. Share sanitized fixtures, not raw captures.
- Report concerns privately to the repository owner via a private channel; do not post sensitive details in public issues.
