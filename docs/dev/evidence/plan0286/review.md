# P286 review

Fixed point f07719ce, candidate3ca4c782. Diff git diff f07719ce...3ca4c782;
one implementation commit. Spec LOCAL-P286, Plan0286. Standards AGENTS,
policies0005/0006/0014/0016/0017 and docs/agents/runtime-proof.md plus Fowler
smell baseline. Primary serial review; no delegation.

## Standards

No accepted hard violation or consequential baseline smell. Existing catalog,
correction and placement owners reused. No new endpoint/schema, version gate,
clock bridge or monitor polling. Shlex quotes recovery commands. Registered homes
and capability gates remain required. Tests use public seams and private tmux.

## Spec

No accepted blocker. Cwd filter precedes candidate limit; exact thread selection
still spans directories. Unbound restore consumes a current correction only for
matching host/environment, UID, home/account, workspace/server/session, server
generation, pane/window and live process birth. Scope mismatch retains the hold.
Correction receipt identity is rechecked before placement. Real-native journey
proves intended existing tab restoration while same-directory peer survives.
The correction does not fabricate observed native identity. Unknown historical
bindings still need operator choice; no guessed assignment is introduced.

Accepted findings Standards0/Spec0; no highest-severity finding. Qualification
is focused Linux/Python3.12; source/installed and real-native proofs are separate.

## Evidence-driven catalog finding

Accepted Spec blocker R1: actual im1 preview twice rejected its first page during
unrelated native WAL writes. Deterministic real SQLite interleaving reproduces
stale_cursor after a successful read transaction.2fb0b6b0 retains that coherent
snapshot while cursor continuation still rejects source changes. Existing
cross-store/scope and changed-page checks remain green. Narrow review of this
added hunk finds no standard violation: SQLite owns snapshot isolation; no new
clock, retry loop, lock or background work. Final installed/native qualification
follows this accepted blocker. No repeated broad review.
