# PR855 review

Frozen base0b87dc2a3baf2440897e7cae7c285f0004bbb918, head36228421041257cc6863925c9c49c3b8f95336dd.
Diff: git diff 0b87dc2a...36228421. Commits3cd302f3/36228421.
Scope: issue854, Plan0280; no native upgrade or client/title force-reload.

## Standards

Reviewed applicable AGENTS/domain/runtime-proof and engineering/validation/testing/
collaboration policy plus Fowler smell baseline. No blocking documented-standard
violation. Multi-adapter changes follow existing contract ownership; generated
metadata catchup documented. No speculative refactoring requested.

## Spec

R1 blocking, verified: remote permission preflight snapshot was not bound to the
locked reconciliation snapshot. Repro changes only registry between authorization
and locked apply; a caller-supplied other snapshot could pass under old scope.
review-red.log observed failure at the public profile operation seam. Remediation
carries the exact authorized snapshot into preview/apply; locked read must equal
both authorized and requested snapshots. Review-green.log records focused checks.
No other accepted blocking finding. Linux-only/unsupported filesystem and no
physical reboot limits retained; explicit migration not silent adoption.

Summary: Standards0accepted blockers; Spec1accepted blocker R1, remediated by
snapshot binding with red/green evidence. Closed-world R1 verification only after
this review; do not restart broad discovery.
