# P292 | Tab format enable works without selectors or repeated preferences

Work item LOCAL-P292. Owner primary / ecochran76. Priority normal.
State OPEN. Ticket state IN_PROGRESS. Branch fix/tab-format-enable-defaults.
Problem: operator expects `codex-wake tabs format enable` to just work. Run from
a pane in tmux session `Claude` it acted on session `default`, and the `Claude`
workspace reported preset `legacy` although slate was already configured.
Causes: (1) the CLI read the session from `TMUX`, which tmux never rewrites when
a tab moves to another session; (2) display preferences are stored per workspace
ID and a new session inherited only the untouched global default.
Scope: resolve the caller's current session by asking tmux for the pane's
session, falling back to `TMUX`; let a workspace without display preferences
inherit the operator's latest workspace display choice when the global policy is
uncustomized; record that choice on workspace configure; reset withdraws it.
Acceptance: real tmux, a pane moved between sessions selects its current
session; a fresh workspace resolves the configured preset; own preferences and a
customized global policy win; `enabled` and `recover_namespace` are not
inherited; global opt-out still dominates; installed bare `tabs format enable`
from the `Claude` session decorates that session with slate and `CC` badges.
Non-goals: automatic formatting of new sessions without enable, changing the
default configure scope, pruning old workspace records, namespace recovery
policy. One serial lane, WIP1. Definition of done: red/green public tests,
focused suites, reviewed merge, guarded deployment, live acceptance.

## Current State

Implemented on the branch with red/green tests. Read-only preview against the
working controller state resolves `slate` for the `Claude` workspace and `$132`
for the caller pane. Remaining: review, merge, deploy, live acceptance.
