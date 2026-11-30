# Plan 0269 | Supervisor poll architecture

State: OPEN
Owner: primary integration agent
Spec: https://github.com/CochranResearchGroup/codex-wake/issues/793
Work items: #795 through #798
Integration branch: `feat/issue-793-supervisor-poll`
Base: `a0f05d6e`

## Scope and acceptance

Deliver bounded per-root poll timing, reuse wake record reads within a root
poll, and avoid unused operator receipt construction during recurring schedule
polling. Retain same-poll visibility, canonical files and lifecycle locks,
cadence, worker bounds, restart recovery, and no-replay semantics from Plan
0264. Qualify the exact installed integration package and rollback in disposable
state. Working-host deployment and Native Codex changes are outside this plan.

## Current State

### Execution ledger

| Issue | Blockers | Owner | State | Write scope |
| --- | --- | --- | --- | --- |
| #795 | None | Primary | Validated | Supervisor status, supervisor scheduler, supervisor scheduling tests |
| #796 | None | wake_reads | Running | Wake record and daemon modules, dedicated read-reuse tests |
| #797 | None | schedule_receipts | Running | Recurring schedule module and its tests |
| #798 | #795, #796, #797 | Primary | Pending | Isolated package acceptance and performance evidence |

Worktree lanes use `issue-793-supervisor-poll`, `issue-796-wake-reads`, and
`issue-797-schedule-receipts` under the repo worktree directory. The primary
owns the shared schedule call-site integration. The daemon supplies the
poll-local record reader and opts out of periodic receipts. Operators still
receive full receipts through normal inspection.

The #795 regression first failed on missing `last_poll`. The focused
`test_supervisor test_supervisor_scheduling` selection passed 22 tests under
Python 3.12 after the change. One retained timing sample per enrolled root is
saved in a single snapshot at most once every five seconds during normal
polling, plus a clean shutdown flush. Unknown CPU time is null.

## Stop and closeout

The lease starts at approximately 11:06 UTC on 2026-11-30 and ends before
14:06 UTC. Start checkpoint closeout by 13:50 UTC. Limit implementation WIP
to three slices. Integrate serially and validate each tip before unlocking
#798. Close child issues from verified evidence on the integration branch.
After ticket closure run one broad review and one bounded TDD remediation
pass. Preserve the parent spec and all working-host state.
