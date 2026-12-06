# Adopt an existing Linux or WSL Wake pilot

Adoption changes only hub/spoke user service ownership. Keep the original peer
IDs, role configurations, PostgreSQL references, journals, grants and Codex
homes. Existing Codex, provider, ingress, database and local Wake services stay
under their original owners. Native Windows adoption is outside this command.

First stage the exact signed release using the standalone lifecycle `stage`
operation. Adoption consumes that operation's verified package inventory; a
hand-extracted directory alone is insufficient. Run as the existing service
UID, in that user's native systemd session. No service identity is provisioned.

Create a private JSON descriptor with these fields (all paths canonical and
absolute):

```json
{
  "schema": 1,
  "pilot": "cooper-wsl",
  "service_uid": 1107,
  "prefix": "/home/wake810/.local/share/codex-wake",
  "version": "v1.0.0",
  "configuration_directory": "/home/wake810/.config/codex-wake",
  "unit_directory": "/home/wake810/.config/systemd/user",
  "roles": {
    "spoke": {
      "config": "/home/wake810/pilot/spoke.json",
      "legacy_unit": "wake-network-pilot-cooper-spoke.service"
    }
  },
  "preserved": {
    "peer_ids": ["cooper-wsl"],
    "journals": ["/home/wake810/pilot/journal"],
    "grants": ["/home/wake810/pilot/grants"],
    "codex_homes": ["/home/wake810/pilot/codex"],
    "credential_references": [
      "/home/wake810/pilot/peer.credential",
      "/home/wake810/pilot/owner.dsn"
    ]
  }
}
```

For Bastion use `pilot: bastion`, its original peer ID, and both `hub` and
`spoke` entries. Include all original private database and CA references.
State paths may contain synthetic fixtures during qualification; do not copy
production credentials or private histories into fixtures or this repository.

The installed module is directly executable:

```sh
python -m codex_wake.release_adoption preview --layout /private/layout.json
python -m codex_wake.release_adoption adopt --layout /private/layout.json --preview-digest EXACT_DIGEST
python -m codex_wake.release_adoption verify --prefix /absolute/installation-prefix
python -m codex_wake.release_adoption reconcile --prefix /absolute/installation-prefix
```

The release's bundled Python can replace `python` in these commands. Preview
reads local files and returns metadata and hashes, without loading raw
credentials or printing private configuration contents. It hashes retained
journal/home/grant content in memory without copying it. It includes original
unit fragments and drop-ins in the preview digest. Review that output before
explicit adoption. Any observed file change requires a new preview.

Before adoption, use the existing owner's approved maintenance procedure to
stop and drain the listed original role services. Adoption holds if any listed
role still has a PID/cgroup or active state. The command does not interrupt
Codex work or infer authority to stop unrelated services. Keep original service
fragments and drop-ins in place. Existing successor units, overrides,
configuration or a current-release pointer cause a hold.

Adoption preserves the original unit settings and effective drop-ins, replaces
only each role's ExecStart with the selected package command, and remaps
relationships between adopted roles. Auxiliary service dependencies remain.
Configuration uses hard links to original regular files so the private config
loader retains its owner/private-file checks; cross-filesystem hard-link failure
holds for explicit reconciliation. Neither journal paths nor private credential
references are rewritten. The command disables original roles and registers,
enables and starts their replacements under the same UID.

Receipts live under PREFIX/lifecycle/adoption.json. Verification checks native
registration, disabled original roles, exact running runtime, local service and
database health, journal integrity, and retained configuration references.
Peer verification remains pending; this does not prove a Message delivery,
OAuth grant exercise, reboot recovery or live rollout acceptance.

An interrupted/failed adoption holds further adoption. Inspect its receipt,
then explicitly reconcile. Reconciliation removes only matching owned outputs
and restores original enablement while retaining an attributable archived
receipt. It leaves the original services stopped; starting them remains a
separate maintenance decision. It refuses changed ownership instead of deleting
someone else's files. Successful adoption is verified, not undone by reconcile.
