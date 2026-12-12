# P286 | Recovery for a current tab absent from the pin

Work item LOCAL-P286. Owner primary. Priority high. State OPEN.
Branch fix/restore-here-recovery-discovery; one serial lane.
Problem: im1/im3 absent from old pin, same cwd; --here gives dead-end selection
error and binding preview lists global recent sessions rather than target cwd.
Outcome: actionable scoped recovery discovery and consumption of an explicit
current-tab correction even if the tab never existed in the pin.
Acceptance: public correction preview scopes candidates to pane cwd; exact
thread selection remains possible. A recorded correction identifies one exact
current tab among same-cwd peers and is revalidated before placement. Changed
pane/server generation or home cannot inherit it. No guessed recency pairing.
Seams: existing bindings preview/correct and select_current, private real tmux
and native SQLite/protocol fixture, then installed read-only operator preview.
Non-goals: launch operator sessions, auto-assign shared cwd, discard pending
attempts, change native version/build selection. Preserve dirty main/other lanes.
Checkout owner primary; cleanup after remote custody or resumable checkpoint.

## Current State

Live read-only evidence: old pin contains only im2. im1/im3 have unknown bindings
without last-confirmed conversation. Existing preview returns global20sessions
and omits im-receipts. Exact intended im1 conversation question pending; no
operator association or launch until selection established. Regression first.

## Evidence-driven scope update

Candidate read-only im1 preview twice fails stale_cursor while native writers
update unrelated sessions. Include first-page SQLite snapshot acceptance under
concurrent writes; retain stale pagination rejection. Deterministic real WAL
write injected during actual SQL scan, no synthetic catalog rows returned.
