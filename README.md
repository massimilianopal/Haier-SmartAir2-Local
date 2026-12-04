# Haier SmartAir2 Local

Unofficial local Home Assistant integration for legacy Haier SmartAir2 air conditioners with the ordinary plaintext word-based LAN protocol, TCP 56800. No cloud account, dependency on the official app, or hardware modification is required.

## Version 0.1.0 — initial reference-device release

**Hardware-tested on one reference model: Haier AS15NS1HRA-WF (Nebula), original WN4616A / KZW-W001 module. Home Assistant 2026.11.3.** Not a general compatibility or long-term stability certification for all SmartAir2 units. Use manual supervised testing first on other hardware.

| Feature | Scope |
| --- | --- |
| Local state | Current and configured temperature, power, mode, fan and oscillation; physical remote state updates |
| Power and mode | OFF, HEAT, COOL, DRY and SMART (HA Auto); selecting an operating mode from OFF powers on directly in the requested mode |
| Temperature | Integer 16–30 °C when on in HEAT/COOL/DRY |
| Fan | Auto, Low, Medium, High when on in HEAT/COOL/DRY |
| Swing | Off, vertical, horizontal, both when on in HEAT/COOL/DRY |
| Connection | Validated status, one supervised local session per device, reconnection, bounded timeouts and readback after commands |

HEAT range endpoints and all fan/swing settings have been verified on the reference appliance. COOL and DRY representative setpoint, fan, swing and mode changes were confirmed by correlated replies and independent readback during the dev.12 manual trials (DRY setpoints 23–25 °C). COOL range was also observed on the remote. Not every combination, endpoint or long-term behavior has been physically verified. SMART controls power and mode only; temperature, fan and swing settings are not writable in SMART or while OFF. No Fan Only, fixed vane position, presets, extra features, automatic discovery or encrypted variants. Unknown settings/layouts are blocked rather than guessed. Packet-reported fan and oscillation settings do not measure actual motor speed or vane angle.

## Install from Home Assistant Marketplace

Use Settings → Marketplace → Add from link, and enter the [official repository](https://github.com/massimilianopal/Haier-SmartAir2-Local). Select Integration if prompted, install and restart Home Assistant. Before configuring, back up and disable/unload any old integration that controls the same appliance. Enter the private IPv4 address, module MAC, supported profile and optional name, confirm local connection, and choose **Enable controls** (off by default for read-only monitoring). Setup sends status queries only.

Existing preview users: the code and integration domain are unchanged, but Marketplace ownership is tied to the repository. Back up first and keep the Preview source installed until the migration is verified; do not delete the configured integration merely to change the source. All-enabled dev.12 entries retain control permissions automatically. Earlier restricted entries retain their existing permissions until changed explicitly. Reconfigure now has one **Enable controls** checkbox for the full supported scope; clearing it disables writes. No change to device identity or entity ID. No automatic writes after upgrade or reconnect, and no automatic replay of unconfirmed commands.

## Troubleshooting and rollback

- If unavailable, confirm the local address/module identity, network access to TCP 56800 and that no competing integration is connected.
- Do not expose port 56800 to the Internet. Back up before upgrading; if necessary, disable the integration or revert to the prior dev.12 build.
- The official SmartAir2 app authenticated but commands failed on a different Wi-Fi VLAN and on mobile data. Commands succeeded when the phone was on the same IoT VLAN as the reference appliance. UDP discovery (7083) and direct local TCP connections (56800) were observed. A subsequent complete TCP capture confirmed that official-app HEAT target changes use the same validated 4D5F group-write opcode and 6D01 status format as this integration; discovery decoding and cloud control remain unverified. This integration does not rely on that app.
- Unexpected state/unsupported values cause controls to be withheld or the command to fail. Check the real appliance state; commands are not retried blindly.
- Report unexpected behavior with redacted diagnostics; do not share raw packet captures, MACs, local addresses, credentials or other private information.

## Optional offline diagnostic tools

`tools/pcap_summary.py` summarizes a local classic Linux SLL2 IPv4 TCP capture without printing raw data or device identities. `tools/quick_test.sh` wraps tcpdump and that parser (requires Python 3, tcpdump, timeout, awk and permission to capture on the local host). Put both scripts in a private local test directory, then run `HAIER_TEST_DIR=/path/to/tests sh /path/to/tests/quick_test.sh APPLIANCE_IPV4 test-name 25`. Perform exactly one manual action after about five seconds. Full reports and raw captures stay in uniquely named local directories; only exact duplicate pushes are omitted from the short display. Never upload raw captures or private identifiers to the public repository. Longer captures remain necessary for reconnect/liveness tests or uncertain results.

## Development records

[Roadmap](ROADMAP.md) · [Compatibility](docs/compatibility.md) · [Implementation status](docs/implementation-status.md) · [Protocol evidence](docs/protocol.md) · [Historical protocol contract](docs/protocol-contract.md) · [Test plan](docs/test-plan.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

## License and credits

MIT. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Unofficial and not affiliated with Haier.
