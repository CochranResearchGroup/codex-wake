# P285 | Current view uniqueness after layout renumbering

Work item LOCAL-P285. Owner primary. Priority high. State CLOSED.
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

PR866 merged and deployed a3d157c1.19 merged installed tests and5 real-native
checks pass;430 source/package files and33 dependency versions match. Installed
read-only fleet preview clears the four false single-view ambiguities: scrapaper
and ls already attached; docs and graphiti restoreable in existing tabs. Current
shared-view holds WebB/Fd2/mr1/mr2 remain. Four unresolved launch attempts were
observed at final preview, including a newly seen ssvps attempt during this audit;
no journal receipt discarded. The unregistered SSH route remains held. Aggregate
fleet differences include independent operator activity. No operator sessions
launched, tab moves/input or associations applied.22 native processes/36 panes
preserved; already-inactive connector/supervisor remain inactive. See deployment.json.
This bounded bug is closed; broader recovery handling remains separate work.
