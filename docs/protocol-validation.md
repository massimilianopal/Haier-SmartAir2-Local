# Phase 1 protocol validation — word-based LAN dialect

> Historical design/test baseline (2026-12-01). For the current release scope, physical results and remaining limitations, see [implementation status](implementation-status.md) and [roadmap](../ROADMAP.md).

**Status (2026-12-01): source review complete; ordinary read/push and existing-adapter ON/OFF/group-write response classes observed; remaining field and safe write-mask validation pending.** This is a proposed evidence collection and codec specification, not an implementation or a vendor protocol specification. Issue [#2](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/2) stays open. The target remains the owner's Nebula AS15NS1HRA-WF with WN4616A / 0011800292B / KZW-W001. No new client, hardware test, production configuration change or release is authorized by this document.

## Pinned source evidence

- D: [ddnlv haier_ac.py](https://github.com/ddnlv/haier-kzw-w002-local/blob/be7778522c396280fab815c41c66a599c4a41568/custom_components/haier_kzw_w002/haier_ac.py).
- B: bstuff [raw command construction](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/lib/raw-commands.ts), [parsers](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/lib/parsers.ts), [session logic](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/HaierAC.ts), [captured status example](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/__tests__/HaierAC.test.ts), [simulator tests](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/src/__tests__/connection.test.ts).
- W: bwitosze [codec](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/codec.py), [LAN transport](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/custom_components/haier_smartair2/local.py). Its V2 codec was verified upstream via cloud; its V3 codec via local TCP. They do not establish target-device compatibility.

Source agreement is not physical verification. D has worked on the target through the owner's existing integration; the first sanitized packet-level target summary is archived in [Nebula passive observation 01](evidence/nebula-passive-01.md). The B captured status validates the ordinary checksum calculation (as previously recalculated in Phase 0); B simulator responses are not additional real observations. No upstream code or fixture is copied here.

## Evidence and decision matrix

All offsets below are zero-based, relative to the inner frame unless marked envelope. Compare against [protocol notes](protocol.md).

| Field / behavior | Source evidence | Initial interpretation / unresolved condition |
| --- | --- | --- |
| Transport and direction | D/B/W build an 80-byte envelope, TCP 56800, 0x2714 TX / 0x2715 RX | Require complete marker and bounded framing; confirm on target |
| Length, sequence and identity | All construct MAC ASCII at envelope 40–51, sequence at 75 and length at 79; upper sequence/length bytes zero in ordinary frames | Require target's identity; confirm upper bytes and response sequence, no correlation by sequence alone |
| Inner framing and checksum | D/B/W construct FF FF prefix, length+3, sum after prefix mod 256; B captured 37-byte status corroborates | Validate RX checksum independently; reject short/malformed/unsupported frames |
| Frame class | D queries 4D01 using type 01; B capture shows type 06 + 6D01. W LAN receives types 02 or 06 without proving both are status | Target observations 01–09: 02/6D01 with echoed sequence for 4D01, 4D02, 4D03 and 4D5F; 06/6D01 seq 0 as duplicate-data or unpaired push. No separate ACK observed; classify unknown combinations separately |
| Current temperature 12–13 | B/W V2 interpret a big-endian word; D uses byte 13 if greater than 10, else byte 15 | Prefer the full word only after target corroboration; no heuristic fallback to another field. Unknown/sentinel values must not be fabricated |
| Group 2, 14–15 | B treats low byte as outdoor temperature and high byte as air quality | Opaque until calibrated; cannot be treated as ambient merely because 13 is small |
| Mode 22–23, fan 24–25 | Agreement on word-based mapping for D/B/W V2 | Confirm actual values and capability/mode restrictions; unknown enums are not coerced into defaults |
| Swing 26–27 | B/W V2 vertical bit 0, horizontal bit 1; D treats any nonzero low byte as vertical | Target observation 04 verifies vertical oscillation bit 0; individual fixed inclinations indistinguishable in tested HEAT status. Observation 05 independently verifies bit 1 horizontal oscillation; writing/preservation remains unverified |
| Power / flags 28–29 | D/B/W V2 power bit 0; B identifies health at bit 3 and additional flags | Confirm power; do not treat all other bits as writable, and do not clear confirmed unrelated features |
| Misc flags 30–31, humidity 32–33 | B reads secondary flags and humidity, W V2 copies whole words into group writes | No supported write mask yet. Do not copy whole status words or blindly zero them; target evidence needed |
| Setpoint 34–35 | D/B/W V2 use +16 °C offset; D clamps to 16–30 °C | Confirm legal range, step and words; no silent clamp or default from unrelated data |
| ON/OFF | D/B separate 4D02 / 4D03; W V2 also represents power in group writes | Dedicated OFF and ON correlated status responses observed (07, 09); ON was followed by overlapping group/poll requests. Isolated ON and mode change from OFF remain untested |
| Group set 4D5F | D zeros auxiliary words; B forces power bit to 1 and preserves health only; W V2 preserves some entire status words but rebuilds group 9 from power | No final write mask: collect observed existing TX/RX plus feature-state changes. Do not use group write until safe payload policy is established |
| Edit while OFF | B explicitly powers on and forces group power bit; D/W may encode off but this does not prove safe behavior | Approved policy: block parameter edits while off unless non-powering behavior is verified; no staging or replay |
| IR and acknowledgments | D does not discriminate status vs other frames; B matches any parsed response with the sequence in flight; W accepts types 02/06 | Target IR changes can generate unpaired 06/6D01 before polls; only valid correlated 02 status plus postcondition can confirm the observed ordinary transactions. Do not equate push with ACK |
| Variant detection | W V3 shares envelope and query, but different status layout and 6001 write; upstream selector relies on cloud type identifier | Word profile only; validate semantic consistency and target identity. Never probe 6001. Length alone is not a general dialect discriminator |
| Unsupported flags/CRC/escaping | Serial references describe optional CRC/escaping; ordinary LAN samples do not establish equivalence | Reject unsupported flags, malformed layouts and uncertain variants. Defer decoding until independent LAN evidence |

Additional source finding: B's inner parser assigns its checksum accumulator to the current byte on each iteration, making its final checksum comparison tautological in the reviewed code. D does not validate the RX checksum; W extracts data without RX checksum validation. Do not inherit these weaknesses. B's captured status has a nonzero inner reserved byte at offset 8; do not assume all reserved bytes in observed RX headers are zero.

## Proposed collection — no new connection to the appliance

Stage A is passive only, using the already-working patched D integration and its existing read-status heartbeat. It must be explicitly agreed with the owner before a capture. Use a bounded capture at a point that actually sees both directions of the existing TCP flow: the HA host/network namespace, or an authorized mirrored port/tap if needed. HA add-on terminals can lack capture utilities, packet privileges or visibility of Core traffic. First check available tools and visibility; do not install tools, change add-on protection or change UniFi configuration in this stage.

- Prerequisite check (read-only in the HA terminal): `command -v tcpdump`, `command -v tshark`, `command -v timeout`. The absence of a utility is not a failure of the Haier device.
- If an appropriate capture tool and permissions are available, use a narrow host and TCP 56800 filter; example after a separately agreed capture window: `timeout -s INT 90 tcpdump -i any -nn -s 0 -c 200 -w /tmp/haier-passive.pcap 'host <LOCAL_AC_IP> and tcp port 56800'`. Replace the placeholder locally, verify the actual interface/namespace; stop after 90 seconds or 200 packets. Do not use `nc`, a new TCP client, or a second integration to obtain status. Do not reload the existing integration merely to capture a handshake. The capture is private; keep it local, do not commit or share it raw. When done, remove temporary private capture files under the owner's control.
- Keep appliance and HA unchanged; record displayed settings, observed ambient reference (if available), and whether the room is stable. Collect at least three request/response pairs from routine polling, or note whether the existing connection is not currently healthy.
- Reassemble TCP streams by direction/session and sequence numbers, removing retransmissions; TCP packet boundaries cannot be treated as frame boundaries. Record only complete frames; if the capture starts midstream, synchronize on a validated boundary. Record direction, frame kind, sequence pairing, lengths, flags, inner type/subcommand/checksum and relevant decoded numeric words. Unknown/unsupported data stays local. If no data is visible, stop and identify an observation point; do not change production settings.
- Record query-to-response timing, mismatches, any unsolicited status and completeness. Absence of spontaneous reports during a short idle capture is not proof that they never occur.

Stage B, separate approval: the owner can change one setting at a time with the physical remote during a controlled window while the same integration continues routine reads; record baseline/change/restoration and state before and after. Start with settings not requiring an unwanted HVAC start. Verify power, setpoint, fan, vertical swing, heat/cool and IR synchronization only where appropriate for the owner's intended operation. Compare paired frames and changes that actually occurred; mode changes can legitimately alter other fields. Use ambient reference readings over normal temperature variation; do not deliberately chill the room or simulate sensor faults. Unknown low values remain unknown without evidence.

Stage C, separate approval and only after safe test design: observe existing integration's ordinary command traffic in a controlled window to infer group write semantics, and later verify off-state/group/ACK behavior with an experimental client only under Phase 3 gates, backup and rollback. No guessed writes, no concurrent client, no artificial disconnects or unsafe HVAC settings during Phase 1. Passive status alone cannot prove safe writable masks or editing while off. Any unresolved mutation behavior stays blocked or capability-deferred; the owner must agree the explicit constraint before Phase 2.

## Fixture contract (specified; not a claim of captured target data)

Fixtures are classified as `synthetic`, `target-derived-redacted`, or (only after licensing clearance) `third-party`. Each fixture stores:

- schema version, dialect, evidence class, observation alias and relative monotonic offset;
- session alias, direction, frame ordinal, sequence byte, associated request ordinal if known;
- envelope/inner length, flags, type, subcommand, checksum observed/calculated;
- expected relevant field values, actual observation and confidence, including unknown values; no recorded private IP, MAC, serial, hostname, precise timestamp, network dump or token;
- an optional independently constructed synthetic frame using locally administered example MAC `020000000001`, or explicitly sanitized known layout after review. Unknown payload data must not be published merely because the envelope MAC was replaced. If redaction alters checksum-covered bytes, explicitly mark regenerated checksum; preserve original checksum-pass/fail as separate evidence.
- negative fixture cases (truncation, wrong checksum/identity/length/flags/type, unknown enum, stale or unrelated response, fragmented/coalesced, wrap, unsolicited) generated synthetically. A negative case cannot claim actual target behavior.

Example **synthetic** status inner frame (no capture, no send):

```text
ff ff 22 00 00 00 00 00 00 06 6d 01 00 13 00 00 00 00 00 00 00 00 00 02 00 01 00 01 00 01 00 00 00 00 00 09 b7
```

The generated example has inner length 37, additive checksum 0xB7 (sum of offsets 2–35 modulo 256), and intended values ambient 19 °C, heat, medium fan, vertical swing on, power on, setpoint 25 °C. A synthetic 80-byte response envelope would carry marker 0x2715, the example identifier, sequence 42 and length 37; total length 117. The arithmetic was checked during design, not executed against a codec or device. No upstream bytes borrowed from a captured fixture.

## Exit conditions

Stage A corroborated ordinary framing, the dual 02/06 response pattern, identifier equality and data equivalence for six cycles. The owner confirmed the baseline displayed state. The ordinary read-status exchange is verified for this observation. Stages B and C establish unpaired IR push and correlated applied-state reports for the observed existing-adapter ON, OFF and group-write operations (observations 02–09). No separate ACK was seen. Remaining field/mutation cases and independent safe write masks are unverified. A complete write mask and off-state behavior cannot be certified by these observations alone: either validate safely in a later approved hardware window, or explicitly constrain the experimental design to the verified subset with fail-closed unsupported mutations. Issue #2 can close as a **design** gate after explicit constrained-scope approval and transfer of unresolved validation items to #5; no unchecked hardware finding is thereby proven. Keep implementation and live test approval separate; #3 (license) and #4 (HA/test gates) must also be settled.

## Offline capture summary helper

`tools/pcap_summary.py` is a Phase 1 diagnostic helper, not integration runtime code. It reads classic PCAP with Linux SLL2/unfragmented IPv4 TCP, reassembles contiguous payload by sequence number, deduplicates identical bytes, skips conflicting streams and reports only relative timing, candidate framing, checksum, sequence pairing/identity match booleans and known status words. Run locally with `python3 pcap_summary.py PRIVATE_CAPTURE.pcap LOCAL_AC_IP`. Do not upload PCAP files. Protect them with owner-only permissions and delete them after review. A same-sequence pair is not proof of a command having applied. This helper does not support pcapng, arbitrary link types, encrypted variants or reliable separation of reused TCP endpoint tuples; captures with gaps or ambiguity require review. A synthetic SLL2 PCAP with a split status frame and duplicated TCP payload was used to check the reader; no live-device outcome has been established by that test.

### Stage A evidence update

The owner's first passive observation is recorded in [Nebula passive observation 01](evidence/nebula-passive-01.md). The diagnostic helper now decodes both type 02 and type 06 candidates, compares matching request/02 identities locally, and compares the preceding 02/06 pair's identity and data equality without exporting raw bytes. The revised helper was tested on a synthetic fragmented/duplicated TCP stream with both response classes. Same-sequence and preceding-response observations are candidates, not proof of causal command execution. The second offline summary of the same PCAP confirms identity equality for all six request/02 and 02/06 pairs, identical data bytes, and only offset 9 different before checksum in both response types. The owner confirmed the decoded baseline state. No additional capture or device interaction took place.

### Stage B evidence update — IR power-on

[Observation 02](evidence/nebula-ir-on-02.md) establishes that power-on by the physical remote can produce an unpaired type 06 status before the next poll. Use identity-validated push while retaining the bounded periodic query. Word 9 bit 4 can change autonomously; no meaning or writable mask is assigned. A revised offline helper compares every observed RX identifier with the last valid TX identifier in the same TCP flow, reports same-sequence TX opcode candidates (including non-query type 02 responses), and shows selected fields for structurally valid 4D5F group writes. Synthetic tests exercise the paired response and group-set display; no device command is sent by the helper. Mutation ACK semantics and further controls remain open.

### Stage B evidence update — IR controls and airflow mapping

[Observation 03](evidence/nebula-ir-controls-03.md) corroborates setpoint and fan changes and an airflow word transition from 0000 to 0001. The physical remote's cyclic fixed/oscillating positions and the exact-model manufacturer manual require us to distinguish actual orientation from oscillation state. Upstream bit descriptions are candidates, not a complete position map. The offline helper now reports changed inner data offsets across successive ordinary status frames, without disclosing unknown payload values. Perform a one-axis-at-a-time mapping in the same HVAC mode; exact angles/horizontal features remain conditional and deferred until justified by target evidence.

### Stage B evidence update — vertical louver cycle

[Observation 04](evidence/nebula-ir-vertical-04.md) confirms bit 0 of word 8 represents vertical oscillation on the target: 0003 oscillating → 0002 throughout all fixed positions → 0003 oscillating. The only airflow change is inner byte 27; other changed bytes are telemetry/dynamic flags. Fixed inclinations remain indistinguishable in the observed 6D01 data. Bit 1 is strongly consistent with horizontal oscillation but requires an isolated horizontal cycle. The existing any-nonzero decoder misinterprets 0002 as vertical enabled; do not carry that assumption or blindly overwrite the other axis.

### Stage B evidence update — horizontal louver cycle

[Observation 05](evidence/nebula-ir-horizontal-05.md) independently verifies horizontal oscillation bit 1 with vertical bit 0 held set (0003→0001 through fixed positions→0003). All four two-bit combinations have been observed; neither axis reveals individual fixed positions in the tested ordinary HEAT status. The existing ddnlv group writer's 0000/0001 swing word may clear horizontal oscillation; observe a normal on-state parameter edit to test collateral changes safely. Keep horizontal write/UI and fixed-angle support conditional/deferred pending explicit scope review.

### Stage C evidence update — existing LAN temperature command

[Observation 06](evidence/nebula-ha-temperature-06.md) confirms one 4D5F command changes the requested setpoint and clears an unrelated horizontal oscillation bit (0003→0001). Owner observed physical motion stop on both axes; vertical enable still set, so physical motion is not equivalent to the configured flag. Immediate RX kept dynamic word9 bit 4 despite outgoing zero. A poll and mutation overlapped; the poll response arrived after the write TX with old state. Correlate 02/6D01 and check postconditions, serialize all requests, accept 06 as state not ACK. Full write-mask verification remains pending. Observe dedicated power off next; any test of off-state edits needs separate agreement.

### Stage C evidence update — dedicated OFF and off-state source behavior

[Observation 07](evidence/nebula-ha-off-07.md) observes dedicated 4D03 with matching applied-state 02/6D01 in 389 ms followed by 06; power bit clears, mode/fan/setpoint/swing settings retained. Later polls reach 1.445 s; no timing cause or final timeout inferred. The existing pinned HA adapter changes local temperature/fan/swing fields when off but gates network apply on power; an off-state UI edit may therefore be local/temporary rather than a safe appliance write. Observe without forcing a raw group command. Explicit ON, independent mask preservation and low/sentinel temperature behavior remain open.

### Stage C update — reported off-state edit, no PCAP analysis

On 2026-12-01 the owner reports that the attempted temperature edit while off reverted to the prior 23 °C and the device remained off. Explicit ON was skipped. The temporary analysis script disappeared after a restart; the capture has not yet been read. The report corroborates the expected UI behavior from source review but cannot establish whether a packet was transmitted. Keep off-state edits fail-closed in the initial design; obtain a sanitized wire summary if available and observe explicit ON in a later intended operating window. See [observation 07](evidence/nebula-ha-off-07.md#owner-observation--off-state-temperature-edit-2026-12-01).

### Stage C update — recovered off-state capture

[Observation 08](evidence/nebula-ha-off-edit-08.md) resolves the prior capture uncertainty: 30 valid frames, ten 4D01 polls, no mutation TX, all returned state off and setpoint unchanged at 23 °C. The owner confirmed the attempted UI change reverted. The existing adapter skips a network edit while off; the protocol's ability to safely edit while off is still unknown. Initial fail-closed/no-staging policy is retained; no additional off-state experimentation is required for it. Dedicated ON remains pending.


### Stage C evidence update — explicit HEAT from OFF

[Observation 09](evidence/nebula-ha-on-09.md): 24 valid application frames, eight TX and sixteen RX, no detected TCP gaps, one flow. The owner selected HEAT when the stored mode was already HEAT. The existing integration transmitted 4D02 (seq 117), then 4D5F at +300 ms (seq 118), then 4D01 at +324 ms (seq 119), before the first response at +407 ms. Each received matching 02/6D01 status and an identical-data 06/6D01 push with sequence zero. The first matched response showed power on and retained setpoint 23 °C, HEAT, MEDIUM and vertical-only oscillation. The group write caused no reported setting change. This supports a candidate dedicated-ON-first design: wait for validated correlated status, check the desired retained mode/settings, and only then consider a necessary, independently approved group write. Do not claim isolated ON-only or changed-mode-from-OFF behavior, or generalize this one HEAT observation to other modes. No new client or command was sent by this project.

Ordinary response classification is now documented for 4D01/4D02/4D03/4D5F on the reference profile. Further unsupported variants remain fail-closed. Low/sentinel ambient interpretation and byte 15, legal parameter ranges/mode/fan restrictions, independent safe group-write masks (including preservation of both verified oscillator bits without echoing dynamic/read-only fields), and explicitly approved conditions for hardware verification remain open. Off-state mutation remains disabled and no unnecessary power cycling is required. The owner agreed to continue with the constrained design on 2026-12-01. The [protocol contract](protocol-contract.md) records the design choices and [#5](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/5) tracks hardware/negative-test gaps; the design gate does not certify hardware safety.
