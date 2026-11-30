# Contributing

The project is in the design phase. Do not submit implementation changes until the scope and design gates in the [roadmap](ROADMAP.md) are approved.

- Use English for code, public-facing documentation, issue titles and commit messages; the original Italian research report is retained.
- Distinguish source-verified behavior, owner-observed hardware, third-party reports, hypotheses and proposed choices. Never invent protocol bytes, test outcomes or supported models.
- For protocol changes, record relevant source revision, sanitized reproducible fixture, behavior, and test coverage.
- Use small focused commits; keep setup, protocol, connection and HA lifecycle separable. Do not add unrelated features.
- No production changes or tests on a physical AC without an agreed test window and rollback. No credentials, real MAC addresses, internal addresses, raw packet dumps, private data or tokens in issues or commits.
- Before copying/porting code, document upstream provenance and applicable license/notice. The project license is still a proposal; do not assume third-party material is cleared.
