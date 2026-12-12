# P289 | Reconcile pending recovery aliases with current native clients

Work item LOCAL-P289. Owner primary. Priority high. State OPEN.
Ticket state IN_PROGRESS. Branch fix/restore-pending-alias. Dependency P287/P288.
Scope: fix historical/current alias multiplicity hiding a verified attachment.
Acceptance: old pending alias and current row agree on an already attached exact
conversation without launching; genuine saved mirrors remain independent;
unobserved launch receipts remain uncertain. No provider turns or receipt discard.
Definition of done: regression red/green, focused suite and installed isolated
native journey, reviewable commit; integration/deployment reported separately.
Single serial lane, WIP1. No independent agent lane needed for this coupled fix.
Non-goals: force shell input, guess missing conversations, erase pending intents,
change native build or replay uncertain launches. Preserve unrelated dirty work.

## Current State

User supplied exact failed batch JSON. Read-only installed reproduction proves
historical ssvps row is incorrectly allow_mirror=True because resolve appends a
current alias. scoped_record selects vanished staging @70 and binding reports
absent, while the same runtime without mirror filtering verifies current @205.
Working checkout main has unrelated GLOSSARY/P276 edits. Lane checkout is needed
for the installed 09ea7f14 baseline ahead of main; retain until committed handoff
or integration, then close after durable custody. Next: regression then minimal fix.
