# Hardware compatibility

**0.1.0 reference-profile hardware validation completed for the owner's AS15NS1HRA-WF/KZW-W001.** Other models are not validated; see [implementation status](implementation-status.md) for precise tested functions and limits.

| AC model | Module | Evidence | Status for this project |
| --- | --- | --- | --- |
| Haier AS15NS1HRA-WF (Nebula, DC inverter) | WN4616A / 0011800292B / KZW-W001; V98533 Y1 / GB20150105 | Owner's [ddnlv issue #1](https://github.com/ddnlv/haier-kzw-w002-local/issues/1), prior integration worked | Primary reference device, representative local controls verified |
| Haier HSU-09HNH103/R2 (Lightera) | 0011800292M / KZW-W002, MK-QTWIFI-03 / LS20160119; G_1.0.00 / e_1.2.03 | [Upstream ddnlv README](https://github.com/ddnlv/haier-kzw-w002-local) | Candidate, third-party evidence only |
| Other SmartAir2 devices | Unknown | Model/firmware dependent | Unverified |

The app name or open TCP port alone does not establish compatibility. Some SmartAir2 appliances use other payload layouts or encrypted connections. hOn, Haismart/U+, SmartHQ, encrypted protocols and hardware/firmware replacement are outside initial scope.

Record future results with exact model, Wi-Fi module and part number, firmware (if available), tested project version, transport/dialect, functional capabilities and recovery/IR behavior. Never include real MAC addresses, IPs or serial numbers. Only move a device to supported after tests on this integration.
