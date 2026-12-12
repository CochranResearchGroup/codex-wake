# P285 | Current view uniqueness after layout renumbering

Work item LOCAL-P285. Owner primary. Priority high. State OPEN.
Branch fix/restore-current-view-uniqueness. One lane; preserve dirty main and other worktrees.
Problem: fleet read-only preview has nine recency ambiguities, including projects
with a single current tab and a clearly newer stored conversation after renumbering.
Seam public restore_recent.resolve with real tmux/SQLite, followed by manual preview.
Acceptance: current physical positions distinguish renumbering from multiple views;
newest is eligible only for one intended saved view and one fresh current view.
Durable bindings/pending intents retain authority. Shared-cwd views remain distinct.
Reuse unique existing destination even if title/number changed; no duplicate window.
Read-only fleet audit only; no operator launch, association write or pending-intent discard.
Scope updated to qualify, review and release this shared restore repair under the standing restore/deploy goal. This ticket does not close broader unresolved fleet restoration.
Checkout isolated for implementation; publish exact custody and normally release at qualification.

## Current State

Reviewed candidate342be2bc passes19 installed tests and5 real-native checks.
Source/package parity verified. Four false single-view ambiguities clear in fleet
preview. Remaining shared-view ambiguity and pending-launch holds are preserved.
Next: publish, merge exact head, install immutable merged package, then read-only
fleet preview. No operator session launch or association application authorized here.
