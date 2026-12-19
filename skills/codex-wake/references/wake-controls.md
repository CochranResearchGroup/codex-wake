# Wake controls

Use the actual native CODEX_THREAD_ID as caller_thread_id. The host configures
the wake root, optional registry and caller root/action grants; tools cannot
select paths or grant themselves scope.

| Outcome | Tool or catalogue path | Note |
|---|---|---|
| Inventory | `wake_list` | optional all_roots:true |
| Cancel eligible records | `wake_cancel` | one wake_id or all:true |
| Persistently hold new delivery | `control.pause` | optional all_roots:true |
| Inspect hold and admitted effects | `control.pause_status` | optional all_roots:true |
| Stop proven owned turns | `control.interrupt` | paused roots required |
| Release hold explicitly | `control.resume` | separately granted action |

Every operation accepts all_roots:true for the host registry snapshot; all selected
roots must be granted. Disabled registrations are included; later enrollments
are outside the snapshot. Default scope is the host-selected root.

For emergency control, pause first, inspect status/in_flight and enforcement,
then cancel eligible records or explicitly interrupt owned turns as authorized.
Only upgraded control-capable readers honor pause. A capable worker observation
is not proof that every possible reader was inventoried. Missing/stale/old-worker
readback is not proof of enforcement. Existing assignments remain running under
pause alone. Native queued-only work holds; unsupported transports remain explicit.
Handoffs depend on their original resident owner, never a takeover or blanket kill.

Inspect each root and actor outcome; successful roots do not erase held ones.
Reconcile ambiguous effects by observation before any retry. Pauses and cancelled
records survive restart. Resume releases only the hold; it cannot restore cancelled
work, restart stopped handoffs, or renew deadlines/budgets. Retain operation receipts.

A host may explicitly enable verified-self list/cancel on its selected root.
That mode requires actual native caller metadata and frozen creator/recipient
provenance. It selects only the caller's own native wakes, including for `all`;
peer IDs and all-root or root-wide controls remain denied. Older records without
provenance need explicit host grants. Listing includes original due/expiry dates.
Do not grant yourself scope or treat a changed host config as proof that an old
MCP connection has reloaded.
