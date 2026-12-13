# P290 | Binding history segment rollover

Work item LOCAL-P290. Related GitHub #826. Owner primary / ecochran76.
Priority high. State CLOSED. Ticket state DONE.
Branch fix/binding-history-segments. Dependency P289 merged, deployment requested.
Scope: unblock observed monitor startup at the 10000-event lifetime limit.
Acceptance: append event10001, retain/read the prior chain, recover an interrupted
pointer across rollover, preserve legacy flat files unchanged, and restart the
production monitor after qualification. Definition of done: red/green public API,
focused checks, reviewed merged source and guarded deployment receipt.
Non-goals: delete/compact/relabel history, erase uncertain restore intents,
change native executable or replay live recovery. One serial lane, WIP1.

## Current State

DEPLOYED dev48-181043a9 from merged PR879, including P289 alias fix from PR877.
57 installed checks PASS9.229s, native9 qualified file hashes match.23native and
25pane processes preserved. Monitor fresh/complete/error-free; all10000legacy
event bytes and66recovery receipt bytes unchanged. No operator restore replay.
Deployment evidence: docs/dev/evidence/plan0290/deployment.json. Source checkout
closes after this closeout has verified remote custody; primary dirty edits remain.

## Initial deployment blocker

P289 activation rolled back when monitor startup failed binding_history_capacity.
Old version fails identically. current.json next_sequence9996, journal has durable
unpublished tail to10000. All native and pane births survived failed activation
and rollback. Monitor crash loop stopped while preserving all state. Retain this
checkout for qualified merge/deploy; remove after durable custody. Next: public
history regression crossing10000 then minimal bounded-segment implementation.

## Source qualification

Public API regression observed red then green.57focused tests PASS10.895s.
Private journal replay retained10000legacy events unchanged and appended19new
segment events. Source review Standards0/Spec0 accepted blockers. Native fixture
now crosses the rollover boundary with real client observations. Event payload
schema1 unchanged; old readers cannot traverse new segment files. Rollback must
preserve files and contain the monitor rather than reset/truncate the journal.

Native9checks PASS17.481s at ed883671, zero provider requests/survivors; fatal-name
lint, policy wiring and diff checks PASS. First native attempt failed at fixture
setup (missing persistent history under finite refresh), retained as evidence;
fixture now seeds from real native observations. Source code unchanged by that
fixture correction. Review confirmed all event readers use the shared resolver.
