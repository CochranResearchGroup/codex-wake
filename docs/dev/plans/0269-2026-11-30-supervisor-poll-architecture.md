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
| #796 | None | wake_reads | Validated | Wake record and daemon modules, dedicated read-reuse tests |
| #797 | None | schedule_receipts | Validated | Recurring schedule module and its tests |
| #798 | #795, #796, #797 | Primary | Validated on the first integrated package | Isolated package acceptance and performance evidence |

Worktree lanes use `issue-793-supervisor-poll`, `issue-796-wake-reads`, and
`issue-797-schedule-receipts` under the repo worktree directory. The primary
owns the shared schedule call-site integration. The daemon supplies the
poll-local record reader and opts out of periodic receipts. Operators still
receive full receipts through normal inspection.

The #795 regression first failed on missing `last_poll`. The focused
`test_supervisor test_supervisor_scheduling` selection passed 22 tests under
Python 3.12 after the change. One retained timing sample per enrolled root is
saved in a single snapshot at most once every five seconds during normal
polling, plus a clean shutdown flush. Unknown CPU time is null. Timing is independent of the recovery authority.

The #797 worker delivered `ca9ac1f5`, cherry-picked as `744bd307`. The
receipt-free schedule tests passed 46 focused tests. Its synthetic A/B
removed 320 inspection probes across 40 polls. The coordinator's normal
daemon test reproduced the remaining caller gap by detecting one restoration
probe before the integration change. GitHub readback verified #795–#798 as
children of #793 and #795–#797 as the prerequisites for #798.

The #796 worker delivered `156d65f1`, cherry-picked as `c33f62f9`. Its
997-record fixture dropped from 2,102 to 1,105 record opens per poll.
The shared schedule wiring is `54fd2f69`. The integrated
`test_recurring_schedules test_wake_poll_record_reads
test_supervisor_scheduling` selection passed 31 tests. The daemon test also
confirms a scheduled wake reaches firing in the same poll while later
inspection shows the same occurrence and deadline. Exact original worker
commits are retained as integration ancestors for worktree custody.

## Review and tracker readback

GitHub verified #795–#798 closed as completed after the first integration
qualification at `0f210446`. The parent spec remains open. The exact wheel
passed nine installed supervisor checks under UID 1017. A separate launcher
run observed fresh worker health on baseline, candidate, candidate restart,
and baseline rollback. The first harness attempt sampled a terminating child
before its exit. The retained follow-up used a bounded exit observation and
found no survivors.

One review compared `git diff a0f05d6e...0f210446` with #793 and the repository
standards. Standards had no accepted findings. The Spec axis had two accepted
findings, both remediated in one test-first pass.

- Medium, blocking. Abandoned in-flight work left the previous successful
  timing visible. The status test reproduced the stale success, then verified
  an uncertain outcome with unknown times after restart. Fix `0bfef61f`.
- Medium, blocking. A completed legacy occurrence triggered an archived
  record read and a redundant history traversal. The root-poll test reproduced
  the read and then verified unchanged settled history with no archived read
  and at most one active read per record. Fix `1cb499c4`.

The candidate package qualification and local affected suite must be repeated
on the remediated source before final closeout.

## Stop and closeout

The lease starts at approximately 11:06 UTC on 2026-11-30 and ends before
14:06 UTC. Start checkpoint closeout by 13:50 UTC. Limit implementation WIP
to three slices. Integrate serially and validate each tip before unlocking
#798. Close child issues from verified evidence on the integration branch.
After ticket closure run one broad review and one bounded TDD remediation
pass. Preserve the parent spec and all working-host state.
