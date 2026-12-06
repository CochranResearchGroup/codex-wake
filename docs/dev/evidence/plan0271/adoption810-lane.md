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

## Implementation validation (local focused tier)

Used the TDD skill at the public executable seam. Exact repeated command:
`PYTHONPATH=src python -m unittest discover -s tests -p test_release_adoption.py -q`.
Red1: missing module; green1: read-only previews of both representative shapes.
Red2: adopt subcommand absent; green2: changed journal refuses exact digest before effects.
Red3: native_adoption_not_ready instead of release_not_verified_staged;
green3: unverified extracted release cannot transfer ownership.
Red4: undeclared credential reference accepted; green4: explicit preservation
coverage required for original role config references. Final focused result4 pass.

Native qualification is a separate public CLI run with actual systemd user
services and the previously signed test release pair in disposable container
2167aa2db027, UID1107/wake810, new PostgreSQL role/database wake810. It never
uses another UID's database/credential/config paths. Existing UID1106/root
fixtures and all live host services remain untouched. The source control-plane
module is overlaid only into UID1107's private extracted qualification runtime;
selected role executables come from the unchanged signed v809.resume1 pair.
This is source/module acceptance, not a newly published artifact qualification.

The initial both-layout native ownership run passed. Follow-up fixture reruns
first exposed retained task-owned configuration destinations and were held
without switching services. The helper now removes only its matching synthetic
configuration hard links between completed samples. These are fixture cleanup
failures, not application/time/provider failures. Native acceptance is repeated
after the final source change; final result is recorded below.

The first strict native health run correctly refused a synthetic hub whose
configured host/environment did not match its disposable native owner. Its
explicit reconcile restored original enablement and left original roles stopped.
The fixture now uses its actual container host and posix environment. This
preserved the separate evidence boundaries between running process ownership,
local application health, peer verification and complete acceptance.

Local checker environment initially lacked cryptography and ruff; the attempted
broader command therefore failed on the missing declared release dependency.
A disposable /tmp/wake810-checks virtualenv installed cryptography and pinned
ruff0.14.2. Final focused commands in that environment:
- `ruff check --select F821,F822,F823` on the3 added/changed Python files: PASS.
- `PYTHONPATH=src:tests python -m unittest test_release_adoption test_release_lifecycle -q`:9PASS.
- `python -m compileall -q` on those files and `git diff --check`: PASS.
No hosted CI was requested. This focused tier does not substitute for #811's
full cross-platform and final packaged-artifact qualification.

## Final native result and custody scope

Final native run PASS: both representative layouts, preserved effective
drop-in environment, exact same-UID fragment/runtime ownership, local
application/database/journal health, and retained synthetic history/grant/
credential-reference bytes. Bastion sample includes an actual failed-start
hold and explicit reconcile before fresh successful adoption. Machine receipt:
`docs/dev/evidence/plan0271/adoption810-qualification.json`.
Module SHA256ef11781e7aa043e25c82e3ddbbffb1699db2577a6c5618410bc73073a0ccc147
matches the native qualification runtime exactly. Qualification helper SHA256
18160cb63dadbf664995b2db82ee7c779a28b29e4d4d4de184fad9b5fd74de15 matches too.

Final fresh native census: zero UID1107 processes; user@1107 stopped; linger
disabled; owned role/legacy units removed after successful samples. No container
stop or unrelated service change. Retain UID1107's synthetic state/receipts and
signed test artifacts for primary's #811 follow-up, review at integration.
This shares the disposable container's kernel and PostgreSQL server but uses
an independent database/role; it is not independent host/reboot acceptance.

Known gates: #808 no-login Windows reboot acceptance remains open; #810 is
not formally closed. No live adoption or new publication is authorized. Parent
owns command routing and rebuilt-artifact/cross-platform #811 qualification.
Suggested routing: top-level `adoption` -> `release_adoption.main(argv)`.
No shared lifecycle/bootstrap file was edited by this lane.
Memory disposition: not_durable for this intermediate lane handoff; primary
owns the qualified whole-plan closeout and its durable memory admission.

Merged primary integration2bd7797b into this lane without conflict. Re-ran
focused9tests and pinned undefined-name checks after integration: PASS. Source
implementation commit30227da5; exact module/helper hashes and signed input
asset hashes are bound in the machine receipt. Branch custody is
origin/feat/issue-810-pilot-adoption. The clean lane checkout is removed after
verified remote custody; branch retained for primary integration. Task-owned
temporary checker environment is removed; reproducible installation commands
above remain. User-scoped synthetic native artifacts remain for primary #811.
