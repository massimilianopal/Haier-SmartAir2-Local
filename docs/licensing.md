# Licensing and provenance decision record

**Status (2026-12-01): source license audit corroborated; original code MIT approved by owner.** No upstream runtime code or raw fixture has been copied into this repository. Independent implementation is the selected approach; research and protocol facts inform the design. This document is not legal advice or authorization to publish.

| Reference | Revision / file | License evidence | Treatment |
| --- | --- | --- | --- |
| ddnlv/haier-kzw-w002-local | [be77785 LICENSE](https://github.com/ddnlv/haier-kzw-w002-local/blob/be7778522c396280fab815c41c66a599c4a41568/LICENSE) | MIT, Copyright (c) 2026 ddnlv | Consulted; no copying |
| bwitosze/haier-smartair2-cloud-for-homeassistant | [56e6695 LICENSE](https://github.com/bwitosze/haier-smartair2-cloud-for-homeassistant/blob/56e6695626512f60a6aeddabd7f493c8344bb966/LICENSE) | MIT, Copyright (c) 2026 bwitosze | Consulted; no copying; acknowledge reverse-engineering lineage |
| bstuff/haier-ac-remote | [204967c library metadata](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/haier-ac-remote/package.json), [Homebridge metadata](https://github.com/bstuff/haier-ac-remote/blob/204967c4886c828570a0d89a32c8ea2d43ccd98d/packages/homebridge-haier-ac/package.json) | MIT declared in both package manifests, Andrew Lavrentev; no root LICENSE at reviewed commit | Protocol research only; no transcription, porting or upstream captured fixture reuse |
| paveldn/HaierProtocol | [Reference](https://github.com/paveldn/HaierProtocol), [LICENSE](https://github.com/paveldn/HaierProtocol/blob/main/LICENSE) | MIT per Phase 0 review; serial rather than LAN scope | Documentation consulted only, no code reuse |

The first two LICENSE texts and both bstuff metadata files were re-read at the pinned revisions on 2026-12-01; root LICENSE for bstuff returned 404, consistent with the earlier tree inspection. No missing license text is inferred or invented. The Phase 0 research report records exact paths and detailed attribution.

## Implementation and distribution rules

- Write original Python based on independently documented wire facts, target-derived sanitized summaries and synthetic test data; do not translate source functions line by line or reuse captured upstream frames. Dependencies in CI must be separately recorded/pinned and their licenses checked.
- Maintain credits in README. If a substantial portion of third-party code or documentation is ever proposed for reuse, review the exact revision and applicable license/notice and record copied paths; retain required notices before merging or distributing. Do not copy bstuff material without establishing the applicable notice/permission context. Any contact with an upstream author requires separate owner authorization.
- Owner confirmed MIT for original project code on 2026-12-01. Use the proposed attribution Massimiliano Pal (GitHub massimilianopal), 2026; [LICENSE](../LICENSE) and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) distinguish project license and reference-only credits. License choice is separate from visibility, public release and HACS catalog submission.
- Use the Haier and SmartAir2 names only to identify compatibility; clearly state unofficial project status; original project icon/branding, no vendor logo or implication of endorsement.
- No raw captures, IPs, real MACs, serials, screenshots or tokens in git, issues or public artifacts. Review any package distribution and notices separately.

See [issue #3](https://github.com/massimilianopal/Haier-SmartAir2-Local/issues/3) and [Phase 0 report](research/phase-0-it.md).
