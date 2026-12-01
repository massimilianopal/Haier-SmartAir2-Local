# Dedicated hardware read-only trial (not a release)

This temporary branch is for the owner's approved local trial only. Main remains simulator-only. No publishing or HACS update/install. Version 0.1.0-dev.1 is not a public release.

- Backup existing patched `haier_kzw_w002` directory and HA settings. Keep the existing entry and disable it (do not delete). Confirm no ongoing old TCP session before connecting.
- Install only `custom_components/haier_smartair2_local` from the exact tested commit, as a separate domain. Do not copy over `haier_kzw_w002`. Restart HA Core to load new source if needed; verify old integration stays disabled.
- Use explicit private IPv4 address, module MAC, reference profile, distinct trial name and acknowledgement in the new config flow. No discovery, no cloud, no public IP, no command write features. The branch refuses setup/probe if any legacy config entry is not disabled and unloaded.
- Verify initial reported power, ambient and target temperature, fan/mode and oscillator bits; compare actual device and IR remote. Keep the original app idle. Capture sanitized local summaries using the established tool and filter TCP 56800. Only 4D01 requests may appear from our integration, plus expected 6D01 responses/push. No physical commands implemented; do not test HA controls beyond rejection.
- Stop at any unexpected behavior. Disable the trial entry before re-enabling the old entry. Verify no remaining new sessions/tasks, then restore old control; if needed remove only the trial directory after disabling it and restart HA. Never connect both clients at once.
- Document sanitized results in issue #5. Do not post PCAPs, device/network identifiers or credentials to GitHub. Separately approve dedicated power tests and group-write mask review later.

The automated tests use loopback and mocks only. A successful CI run is not proof of hardware compatibility.
