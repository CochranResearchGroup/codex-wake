# P278 | Reconcile the dirty primary checkout

State: OPEN
Work item: #845; bounded primary-sync packet under broader #420.
Owner: ecochran76 / primary coordinator.
Branch: chore/reconcile-dirty-main; base4b9408a924ce879e758b6ac049696897644bc91c.
Scope: preserve and reconcile19dirty files, synchronize primary, publish unique design.

## Current State

Primary main is clean at canonical4b9408a9 after a verified exact snapshot on
archive/dirty-main-20261210, commit4c971626ee385176a994bd83c698f00d9c939bdf.
Worker classifications complete; recent unique design integrated into this branch.
Review1/TDD1 and final PR/custody/readback remain. No old spec is reopened.

## Objective and non-goals

Preserve every original byte, retain current upstream source and lifecycle claims,
restore missing accepted design meaning, and leave primary clean/current. No
implementation of unfinished P276/P233 designs, no feature837 merge, no native
source or version change, no production effects or unrelated worktree cleanup.

## Execution graph and acceptance

Three independent ready units, then one serialized integration/review/closeout:

| Unit | Owner | State | Acceptance evidence |
| --- | --- | --- | --- |
| P278-SOURCE | primary | CLOSED | Dirty background-observation patch superseded by d855d52d; stricter permission-denial protection retained; existing4attention tests PASS3.283s. |
| P278-DOCS-OLD | /root/reconcile_historical_docs | CLOSED | Eleven historical files classified; exact archive custody for unique P233/P264/P265/HF19 bytes; current lifecycle metadata preserved. |
| P278-DOCS-RECENT | /root/reconcile_recent_docs | CLOSED | Six recent files classified; P27618decisions and six terms imported; multiple attachments clarified; stale P277 projection archived. |

Worker reports and exact19file SHA manifest remain in private qualification
dirty-main-reconciliation-20261210. Registry and Git refs retain their authority.
Existing #420 broader Wake/native worktree gates stay open; #837 remains delivered
on its separate preserved branch. Publication is not production deployment.

## Validation and done

Compare every snapshot file to archive bytes; verify remote exact archive SHA.
Validate focused existing schedule behavior, planning audit and documentation
links/diff. No new tests for documentation-only preservation. Run one fixed-base
Standards/Spec review; one bounded TDD remediation disposition follows findings.
A documentation finding uses existing audit at its seam; no invented product test.
Use local checks and skip hostedCI. Done requires reviewed publication, clean
primary at fresh canonical main, unchanged unrelated worktrees and previous
stashes, normal owned-checkout removal after custody.

## Allocation and continuation

New allocation started2026-12-10 04:32:54Z. Hard ceiling07:32:54Z; stop substantive
work by07:10Z and checkpoint by07:20Z. Use StableTime for deadline authority.
One broad review and one post-review TDD invocation maximum for this packet;
previous837 review counts remain separate and are not rerun.
