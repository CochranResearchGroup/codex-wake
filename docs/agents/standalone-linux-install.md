# Standalone Linux installation

Use the five Linux lifecycle scripts from one pinned Wake source revision's
`scripts/` directory. They are shell bootstrap tools; no source build, Fleet,
Python installation or Rust toolchain is required. Keep the scripts together.
The immutable release archives contain Python, dependencies, modified Codex and
the hub/spoke systemd units. Current published package: `v0.22.0.dev44`.

Prerequisites: Bash, curl, jq, OpenSSL, tar, coreutils and a systemd user manager.
Provide PostgreSQL and, for a deployment using it, an enrolled Tailscale client.
Provision these separately; Wake does not upgrade them. Obtain the release
public key independently and compare its raw Ed25519 SHA-256 fingerprint with
https://github.com/CochranResearchGroup/codex-wake/issues/805#issuecomment-7441959621
before using it. Keep configuration and credentials outside release directories.

Run as the service owner, with a working user manager:

```sh
scripts/install_linux_release_set.sh --fetch /tmp/wake-release PUBLIC_KEY v0.22.0.dev44
scripts/configure_linux_release.sh v0.22.0.dev44 hub /absolute/private/hub.json
scripts/check_linux_release.sh v0.22.0.dev44 hub
systemctl --user start codex-wake-hub.service
scripts/verify_linux_service.sh v0.22.0.dev44 hub
```

Use `spoke` instead of `hub` for the spoke role. Select
`check_linux_release.sh --require-tailscale TAG ROLE` when transport requires
Tailscale. The check performs a real PostgreSQL query and checks the selected
Tailscale backend. Missing prerequisites fail before reporting ready. Omit
`--fetch` when supplying an offline directory containing the signed manifest,
signature and both platform archives. An existing staged release is refused.

Hub JSON follows the existing external connector configuration. Spoke JSON
contains `root`, `bindings`, `origin`, `peer_id`, `credential_file`,
`owner_dsn_file`, `directory`, and optional `ca_file`. Use absolute existing
file references, private credential/config files and a private journal root.
The hub must enroll the matching spoke identity before connected verification.
Registration validates configuration, enables the native unit and selects the
staged release. It refuses overwriting existing configuration or switching an
existing installation to another version. Adoption and updates are separate
operations.

For startup without login, an administrator enables lingering once with
`loginctl enable-linger SERVICE_USER`. Enabling a unit alone does not establish
that host prerequisite. Verify it on the target host.

Identity verification reports the exact selected runtime hash, service PID and
role. Verify application health separately: fetch the hub's configured
`/.well-known/oauth-protected-resource/mcp` endpoint and confirm anonymous MCP
requires authentication; run the installed spoke's
`wake-network-spoke --config CONFIG tick` and require `ready` with no failures.
After a disposable reboot repeat these checks and confirm new service PIDs.
Temporary peer unavailability must remain attention/pending rather than a
successful connected-health claim.
