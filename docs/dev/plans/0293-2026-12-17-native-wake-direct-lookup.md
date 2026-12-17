# Plan 0293 | Native wake direct lookup

State OPEN. Ticket state IN_PROGRESS. Branch fix/native-wake-direct-lookup.

## Purpose

Adopt an uncommitted change found during worktree consolidation in the
`native-wake-locked-lookup` worktree. Evaluating or dispatching one native wake
reread every active record under the lifecycle lock, so each poll read unrelated
history twice.

## Change

`records.find_active_native_record` reads `pending/<id>.json` directly for a
`wake_intent_` identifier with schema 6 to 9, the only directory those records
occupy, and otherwise falls back to `find_record`. `native_intents.evaluate` and
`dispatch` use it.

## Current State

Implemented on the branch. Remaining: review, merge, deploy.

## Validation | 2026-12-17

Base origin/main 76d4693e. Interpreter: installed release dev48-422a4b39 python
with PYTHONPATH=src:tests. New test fails without the source change (2 reads of
unrelated history) and passes with it. `test_wake_poll*.py` OK,
`test_*intent*.py` OK, `test_*nativ*.py` 148 tests with one error in
test_wake_network_native missing-binding hold, which fails identically on
unmodified origin/main and is left as found.
