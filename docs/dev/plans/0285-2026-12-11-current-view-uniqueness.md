# P285 | Current view uniqueness after layout renumbering

Work item LOCAL-P285. Owner primary. Priority high. State IN_PROGRESS.
Branch fix/restore-current-view-uniqueness. One lane; preserve dirty main and other worktrees.
Problem: fleet read-only preview has nine recency ambiguities, including projects
with a single current tab and a clearly newer stored conversation after renumbering.
Seam public restore_recent.resolve with real tmux/SQLite, followed by manual preview.
Acceptance: current physical positions distinguish renumbering from multiple views;
newest is eligible only for one intended saved view and one fresh current view.
Durable bindings/pending intents retain authority. Shared-cwd views remain distinct.
Reuse unique existing destination even if title/number changed; no duplicate window.
Read-only fleet audit only; no operator launch, association write or pending-intent discard.
Qualification source only; ticket does not close broader unresolved fleet restoration.
Checkout isolated for implementation; publish exact custody and normally release at qualification.
