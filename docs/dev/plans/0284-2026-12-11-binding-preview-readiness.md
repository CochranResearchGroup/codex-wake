# P284 | Read-only recovery previews report readiness

Work item LOCAL-P284. Priority high. Owner primary. State DONE (source qualification only).
Branch fix/binding-preview-readiness. WIP one lane, dependency P283 integrated.
Source qualification target; no live association write or operator session launch.
Problem: pairing preview is held by terminal state although it changes no input.
Do not attribute original failure to a later pager: operator clarified chronology.
Outcome: public binding preview returns the proposed association and separate
readiness. Correction writes continue to enforce fresh readiness and target guards.
Seam public CLI/MCP/API owner with private real tmux and native SQLite fixture.
Acceptance: idle shell with alternate-screen flag reproduces original hold, preview
becomes readable without input/screen/process change, write still holds; actual
foreground work and active-client conflicts cannot be bypassed by a read-only pin.
Checkout isolated to preserve dirty main; retain exact source/red-green evidence,
publish clean branch and normally release checkout at source qualification.

## Diagnosis and source qualification

Root cause shared write-time readiness guard in read-only preview. Public CLI
regression red; mode-only minimized probe holds catalog/selection/shell PID fixed,
no children, toggles only alternate screen: off returns preview, on fails busy.
Thus foreground jobs and stale native metadata are not required. The later pager
snapshot cannot establish the operator's original cause; chronology retained.

Source b385102f returns association preview plus readiness.can_record/reason and
terminal state. Actual correction re-evaluates strict readiness before writing.
The same unready preview pin cannot bypass guards. Draft, screen and pane process
remain unchanged. Source2PASS3.259s and packaged2PASS3.789s include existing CLI,
MCP and protected API correction/authorization/idempotency checks.438files match.
Actual mr1/mr2 packaged read-only previews now return selected proposals with
recording readiness held, alternate-screen state visible. No association writes,
operator terminal input, live restore, installed-link changes or deployment.

validation.json owns exact receipts. Broader pair-apply UX and current-target
correction consumption across old pin renumbering remain separate follow-up,
not solved by this display/readiness fix. Publish source branch, then normally
release checkout after exact remote custody. Unrelated main edits retained.
