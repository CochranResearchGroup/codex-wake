# P290 | Binding history segment rollover

Work item LOCAL-P290. Related GitHub #826. Owner primary / ecochran76.
Priority high. State OPEN. Ticket state IN_PROGRESS.
Branch fix/binding-history-segments. Dependency P289 merged, deployment requested.
Scope: unblock observed monitor startup at the 10000-event lifetime limit.
Acceptance: append event10001, retain/read the prior chain, recover an interrupted
pointer across rollover, preserve legacy flat files unchanged, and restart the
production monitor after qualification. Definition of done: red/green public API,
focused checks, reviewed merged source and guarded deployment receipt.
Non-goals: delete/compact/relabel history, erase uncertain restore intents,
change native executable or replay live recovery. One serial lane, WIP1.

## Current State

P289 activation rolled back when monitor startup failed binding_history_capacity.
Old version fails identically. current.json next_sequence9996, journal has durable
unpublished tail to10000. All native and pane births survived failed activation
and rollback. Monitor crash loop stopped while preserving all state. Retain this
checkout for qualified merge/deploy; remove after durable custody. Next: public
history regression crossing10000 then minimal bounded-segment implementation.
