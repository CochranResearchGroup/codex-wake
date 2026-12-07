# Manual recovery of the saved terminal environment

State: CLOSED
Spec #813. Integration branch feat/spec813-manual-restore, base d855d52ddc509abc1c259b5f3d1a8bbec9870303.
Current lease 02:04:40–05:04:40 UTC on December 6. Stop new implementation by 04:40 UTC and checkpoint before expiry. Earlier lease results remain recorded below.
Coordinator owns the integration checkout and #814. Use isolated owned terminal servers and local checks.
One post-ticket review and one TDD remediation pass completed. The checkpoint below records the final resource measurement.

## Current State

| Ticket | Blockers | State |
|---|---|---|
| 814 | none | validated and closed, coordinator, 2c5cc7d3 |
| 815 | 814 | validated and closed, /root/issue815, worker 4e3bd806 integrated 813f19f1, dispatch c2b88f99 |
| 816 | 815 | validated and closed, /root/issue816, installed acceptance and d8f2d4a9 compatibility tests |
| 817 | 815 | validated and closed, /root/issue817, 41dbb5e8 plus 935d0ebb receipts |
| 818 | 817 | validated and closed, /root/issue818, 396cd09c integrated 4443df02 |
| 819 | 815 | validated and closed, /root/issue819, 87333d56 integrated 98461378 |
| 820 | 814,817 | validated and closed, /root/issue820_final; final package 1f856ce0 passed all 36 sustained checks |

Acceptance is the published spec and per-ticket GitHub criteria. Retain SHA, validation and worker evidence on each transition.

## #814 validation

The isolated installed CLI passed the two-session stock/modded process-fixture test after manual rename, move and server loss. Exact conversation fields were checked through the shared monitor seam. 18 focused checks passed across roster, monitors, traits and generated command contracts. Installed prefix was disposable. The separately measured baseline and frozen comparison budgets are in docs/dev/evidence/plan0270/roster-baseline.json.

Follow-up installed native acceptance used three actual Codex 0.174.0 clients with synthetic histories and a private tmux server. The roster retained all three exact conversation IDs, the executable digest, the owning endpoint and the model provider. The trap saw zero requests and the owned process census was empty. See docs/dev/evidence/plan0270/roster-native.json. GitHub readback confirmed #814 CLOSED/COMPLETED.

## #815 validation

The worker qualified stock and modded clients in its installed prefix. The coordinator independently repeated installed stock acceptance at both the integrated code commit and the per-row dispatch seam. Native shell, loopback SSH, attached Byobu, original shell PID, unsent draft, active focus, occupied slot fallback, moved live client and idempotent rerun all passed. Both home replacement and ambiguous selection held. 12 coordinator unit/contract checks passed. The concise installed evidence is in docs/dev/evidence/plan0270/selection.json.

## #819 validation

29 focused integration checks passed. An isolated installed Codex Bots service used a controlled native adapter to reuse the existing owner and recover the missing owner for the same thread. Focus remained unchanged. See docs/dev/evidence/plan0270/app-owner.json.

## #816 validation

After two isolated Byobu restarts the installed client retained the original 40-window selection, preserved two new windows and skipped one deliberately closed conversation. Explicit restore recovered that conversation. Six real native conversations had exactly one client each. A separate deterministic test exercised 40 distinct conversation bindings. Twelve integration tests passed, including read-only pre-upgrade state resolution. See docs/dev/evidence/plan0270/history.json.

## #817 validation

The coordinator repeated installed native acceptance with two distinct loopback SSH terminals, exact conversation reuse after a move, and selective recovery during a listener outage. The latest observation retained the prior evidence and shared a retry schedule. Twenty integrated focused checks passed. Worker receipts include controlled unloaded-history recovery at docs/dev/evidence/issue817/direct-ssh.json.

## Integration diagnostics

An early Python 3.11 full discovery run completed 2,999 tests with 31 failures,
16 errors and 13 skips. The run began while integration was still in progress.
Replaying the failing cases used a private temporary home, the installed venv
on PATH, the underlying Rust toolchain, the optional PostgreSQL Python driver,
and the WSL StableTime configuration. The planning audit caught a missing
plan state and section, both corrected in e33e183c. The corrected active-plan
audit passes.

The repeated 29-test selection on the integration and base checkouts had the
same 19 assertion failures (schema read versions and permission convergence).
The integration checkout additionally encountered a PowerShell/WSL bridge
timeout. A single-test repeat reported Windows-to-WSL vsock accept error 110.
The original transient diagnostic logs under
/tmp/spec813-ci311-wsl/tests.log and /tmp/r813-{head,base}-env/tests.log
were lost across the environment interruption. The historical summaries above remain.
These diagnostics leave the repository-wide suite red on this host.

## #818 validation

The integrated installed CLI reused one manually reconnected SSH view and opened exactly one additional source window against the surviving physical tmux session. Independent input/output, resize, focus, draft, and subsequent close/reopen passed. Explicit remote rebuild recreated the saved layout. All owned processes exited and the provider count stayed zero. Twenty-six integrated tests passed. Windows psmux lacks the required SSH-to-terminal identity and pinned window stream. See docs/dev/evidence/plan0270/nested.json.

#818 replay at 3b2d9c84 passed with the shared SSH worker and persisted nested layout. One physical remote session survived, no provider requests fired and zero owned processes remained. #820 retains its counterbalanced failure in tracking-before-census-reuse.json. The frozen ceilings still apply.

## #820 validation

The two 50-tab enabled/disabled pairs at e97a47a3 passed all 36 checks. Worst upper bounds were +0.0984 CPU percentage points at idle and +0.9505 during changes. Maximum added RSS was 8,101,888 bytes. Both enabled arms had zero idle per-tab writes or probes, with one retry schedule per destination scope. See tracking-overhead.json and tracking-overhead.md under docs/dev/evidence/plan0270.

The first post-remediation comparison at 1a9260b6 exceeded the idle budget (2.168% enabled versus 1.400% disabled, +0.768 percentage points). #820 has been reopened. Preserve this run and require the same four-arm measurement for any repair. Parent #813 remains open pending that result.

The subsequent Python 3.12 full discovery ran 3,026 tests (22 failures, 9 errors, 14 skips). The errors came from release-build disk preconditions, with failures also in release workflow, goal supervision, schema and permission tests. None were in the manual recovery modules. The isolated final pre-cache-patch wheel passed all 133 focused Python 3.11 tests and the installed product smoke. The final-qualification wheel will be identified by source SHA alongside its measured report.

## Lease checkpoint

Six implementation tickets (#814–#819) closed. #820 and parent #813 remain open. The four-arm installed 50-tab benchmark at c72e8ca0 passed 34 of 36 checks. The conservative added CPU cost was 0.6173 percentage points at idle in pair one (limit 0.25), and 1.4439 points during changes in pair two (limit 1.0). All memory comparisons passed, with peak added RSS of 6,397,952 bytes against the 8 MiB limit. Idle per-tab probes, recurring roster writes, and destination backoff checks passed. The next performance investigation should profile the complete monitor process tree during idle publication and tab changes before repeating the same counterbalanced measurement. Current evidence does not isolate the CPU cost to one function.

Replay of the checked-in tracking-review-c72e8ca0.json reproduced exactly pair_1_idle_cpu and pair_2_changes_cpu. Independent installed CLI acceptance retained stock and modded bindings through terminal loss with zero provider calls. All 26 final focused roster, history, placement and SSH tests passed. Re-running 12 release and goal tests with adequate temporary disk space passed all 12. Schema and permission assertions still prevent a clean repository-wide result. See docs/dev/evidence/plan0270/tracking-reviewed-source.md for the four measured arms.

## Renewed lease

The operator resumed #820 on 2026-12-05 through 17:00 America/Chicago (23:00 UTC). The coordinator retains integration ownership and /root/issue820 owns the bounded CPU diagnosis and repair. Preserve all frozen limits and failed receipts. Reserve final qualification and closeout before 22:45 UTC.

## Renewed-lease measurement

At a2445731 the counterbalanced installed run passed all four idle/change CPU comparisons. It failed first-pair change memory (+33,693,696 bytes) and the original phase-local remote-request check. Full receipts and the interrupted sampler traceback are preserved in tracking-mixed-qualification.md. Process attribution found large Python pre-exec children in ordinary tmux formatting batches in both tracking modes. Parent-side executable resolution alone did not eliminate that peak. The current bounded work is launch-path memory reduction followed by the same resource limits.

The sampler now reads process name and memory from one stat record to tolerate processes exiting during sampling. The SSH verifier correlates each source request with its destination receiver and native peer across phase boundaries, requiring exactly one destination census and zero idle per-tab reads. Historical receipt verdicts remain reproducible. Both deterministic sampler and lifecycle regression tests passed independently. Stock partial-history, modded and direct-native installed acceptance at a2445731 passed, as did 33 focused recovery/observer tests.

## Final scope and acceptance

Spec #813 and implementation tickets #814–#820 have fresh GitHub readback as closed/completed. The published feature branch owns the implementation and evidence. Integration into the default branch remains pending. Continuous local, SSH and app-owned observation, manual selection, cross-reboot reconciliation, exact conversation reuse and explicit nested recovery are covered by the ticket receipts above.

One two-axis review and one TDD remediation pass addressed all five behavioral findings. Final package source 1f856ce04099b6b49de7b8c5ce8a95c1d5d1505a passed 51 focused tests on each of Python 3.11 and 3.12, undefined-name lint and policy checks. Independent comparison found all 410 installed Python sources equal to this checkout. Installed stock recovery across two outages, modded recovery, direct native SSH and partial JSON/text listing passed. Provider turns were zero and all owned native fixture processes exited. Final machine-readable evidence is docs/dev/evidence/plan0270/final-acceptance.json. Cold manual probes can still return partial evidence, now explicitly reported with workspace reasons.

The single predeclared sustained D/E/E/D experiment used 130-second healthy windows, the original five-second rename cadence, original 125-second outage and every frozen numerical limit. All 36 checks passed and independent replay agreed. Worst conservative added change CPU was +0.752310 percentage points against +1.0, and peak added RSS was 4,923,392 bytes against 8,388,608. Idle CPU was lower in both enabled arms. Idle per-tab reads and recurring roster writes were zero, and the shared outage schedules and all process cleanups passed. The raw receipt and protocol decision are tracking-sustained-final.json and tracking-sustained-final.md. Earlier failed 65-second experiments remain preserved.

The broader repository suite has historical schema/permission failures recorded above. Applicable final checks ran locally. GitHub hosted CI was skipped under repository policy. The feature branch and individual worker commits retain verified remote custody, and task checkouts are released at closeout.

P271 subsequently repaired the historical suite failures. Comprehensive isolated Python 3.12 validation passed 3,044 tests with 16 environment skips at 1952737a; see [Plan 0271](0271-2026-12-06-recorded-suite-failures.md).
