# Pilot adoption implementation lane (#810)

Owner: /root/adoption810, delegated by Plan0271 primary.
Branch: feat/issue-810-pilot-adoption, based on35f1cd51.
Worktree: issue-810-pilot-adoption under the standard codex-wake worktree root.
Purpose: isolated adoption module, public CLI and disposable native qualification.
Write surface: release_adoption.py, test_release_adoption.py, this lane receipt,
optional dedicated qualification helper. Primary owns shared lifecycle routing.
Cleanup trigger: remote custody and primary handoff/integration. Review at handoff.
No nested agents. No live pilot changes, publication, reboot or model turns.
Formal #810 closure remains dependent on #808 acceptance.

## Contract and test seam

Public `python -m codex_wake.release_adoption`: metadata-only preview,
exact digest-bound adoption, same-owner native user-unit registration,
verification and explicit interrupted-attempt reconciliation.
Existing role services must already be stopped and their cgroups empty;
adoption cannot authorize interrupting active work. Preserved paths stay in
place; configuration links retain original configs and credential references.

## Read-only pilot metadata

Cooper WSL peer cooper-wsl uses wake-network-pilot-cooper-spoke.service;
its effective config is spoke-81775880.json below
~/.local/state/codex-wake-network-pilot-cooper. The separate codex/local/provider
units retain ownership. Original state references are journal/, peer.credential,
owner.dsn, directory.json and the dedicated codex/ home.

Bastion peer bastion uses codex-wake-network-pilot-{hub,spoke}.service under
the existing owner. Effective spoke config is spoke-81775880.json below
~/.local/state/codex-wake-network-pilot; hub uses hub.json. Existing drop-ins
select the81775880 spoke and a0f05d6e hub. Stock Codex, native PostgreSQL,
provider and ingress units are separate and must remain outside adoption.

Metadata source: native `systemctl --user show` (Id, FragmentPath, ExecStart,
User, DropInPaths), read-only on both hosts; private config selectively read
for paths/peer ID only. No private content was copied into Git or fixtures.
Disposable qualification maps these shapes to newly generated synthetic state,
private references and UID1107 in the existing disposable Linux container.
