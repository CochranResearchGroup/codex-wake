# P286 | Recovery for a current tab absent from the pin

Work item LOCAL-P286. Owner primary. Priority high. State CLOSED.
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

## Delivery

PR868 merged/deployed9a7e457a.22 merged installed tests and7 real-native checks
pass.430 codex_wake files/33 dependency versions match; native build unchanged.
Installed im1 candidate preview succeeds and contains only im-receipts sessions.
Initial activation rolled back on three disappearing old shell panes; actor
unknown, all native births preserved. Retained failed receipt; fresh identical
guards succeeded with28 native processes/33 panes preserved. Connector/supervisor
remain preexisting inactive. No operator associations, input or restores applied.
Engineering repair closed; actual im1 conversation choice remains pending.

## Superseded recovery choice

P287 closes the former manual im1-ID question: bindings take precedence and absent
bindings use distinct recent sessions across same-cwd tabs, accepting mixed order.
No operator association was applied by either delivery. Historical observations
above remain evidence of the earlier conservative policy.
