# PR858 review and adjudication

Frozen baseb9c4243c, head7b0e37d9. Command git diff b9c4243c...7b0e37d9;
commits ef48ba6b,f5590256,7b0e37d9. Independent read-only workers:
/root/p281_spec_review and /root/p281_standards_review. Both complete; primary
reproduces/adjudicates, workers did not edit or run tests.

## Standards

R1 accepted blocking: explicit guest-monotonic probe deadline can stall/extend
under WSL drift. Public preview red with guest clock reads forbidden. Replaced
with the existing kernel _TransportFuse8 solely as blocking-I/O abort, no elapsed
measurement/admission evidence and no counter bridge/producer. This uses the
AGENTS ordinary OS wait/I/O fuse exception; it adds no application time authority.
Frozen-clock quiet probe returns held after kernel abort. Native resource cleanup
and syntax/policy validation follow the same source receipt.

R2 accepted blocking after primary evidence: leader exit skipped escalation for
SIGTERM-ignoring descendants. Public fake native emits genuine-protocol title/
canary and spawns a SIGTERM/SIGHUP-ignoring child. Red observed child still alive;
new cleanup preserves unreaped leader PID, waits with WNOWAIT, then SIGKILLs the
owned group before final reap. Green establishes no live child. No early poll
reaps the group leader, avoiding PID reuse signalling an unrelated group.

No other accepted hard standard or consequential smell finding.

## Spec

R1 duplicated Standards finding, same disposition and evidence; no second repair.
R3 nonblocking cache contract note: current key is executable digest/schema1;
future probe-contract changes must revise schema or include new immutable inputs.
No current contract failure established; no speculative cache redesign added.
Selection boundary, explicit pins/null overrides, no version allowlist, scoped
native identity and guarded preview/apply otherwise match issue857. No Windows/
SSH/provider/working-client claims added.

Summary: Standards2accepted blockers R1/R2 remediated; Spec1duplicated accepted
blocker R1 remediated, R3 nonblocking contract-maintenance note retained. Closed-
world verification only; do not restart broad review discovery.
