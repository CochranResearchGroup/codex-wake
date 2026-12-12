# P284 | Read-only recovery previews report readiness

Work item LOCAL-P284. Priority high. Owner primary. State IN_PROGRESS.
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
