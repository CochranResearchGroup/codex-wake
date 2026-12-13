# P289 | Reconcile pending recovery aliases with current native clients

Work item LOCAL-P289. Owner primary. Priority high. State CLOSED.
Ticket state DONE. Related GitHub work item #826. Branch fix/restore-pending-alias. Dependency P287/P288.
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

## Validation and delivery boundary

Source fix implemented at71c65596. Multiplicity regression observed red then
green; real-native public reconciliation observed attached-elsewhere red then
green.46focused tests PASS11.304s, native8checks PASS22.805s with zero provider
requests/owned survivors. Fatal-name lint and diff checks PASS. Receipts under
 docs/dev/evidence/plan0289/. Primary review preserves explicit saved mirrors,
identity/home/build and unknown-launch guards; no native build changes.
Candidate production read-only preview correctly reports historical ssvps/im2
attached and ach2 staged relocation pending. Private preview evidence remains in
user state, outside Git. No production restore or receipt changes by this agent.
Working prefix remains dev46-09ea7f14. Branch is local committed custody, not
integrated, published or installed. Retain checkout for integration/installation
handoff; owner primary, next review at operator installation direction. Source qualification is complete; PR877 carries the authorized integration.
Working-host deployment is separate; original all-tabs generic error is
unproven, and genuinely absent prior clients are still fenced without replay.

## PR review

PR877 published for related issue826. User explicitly requested PR, review and
merge. Review fixed point origin/main1ae43b69; Standards0/Spec0 accepted code
blockers, publication metadata corrected. Reviewed head7ae85010 has46focused
checks PASS16.023s; lint/policy wiring/diff checks PASS. Runtime source hashes
match native8 qualification. Source plan CLOSED; installation is not included.

## Integration readback

PR877 squash merged74dff75fd64bdec4c399a0c08aba2828c404b02d on origin/main.
Remote main and PR merged state verified; merged runtime files equal qualified
branch bytes. No install. Primary checkout fast-forward was safely refused due
to unrelated GLOSSARY edits; original GLOSSARY/P276 bytes preserved. Task-owned
checkout closes after this integration metadata is merged; remote branch retains
the reviewed pre-squash source. No other worktrees or services changed.

## Authorized deployment

Operator requested deploy after merge. P289 initial dev47 activation exposed the
inherited binding journal capacity crash and rolled back without client/pane loss.
P290 repair merged via PR879; combined exact source181043a9 deployed as dev48.
Monitor is fresh/complete. See plan0290 deployment receipt for exact counts and
remaining live restore limits; no uncertain launch receipt was discarded.
