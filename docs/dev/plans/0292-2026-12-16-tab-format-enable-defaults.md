# P292 | Tab format enable works without selectors or repeated preferences

Work item LOCAL-P292. Owner primary / ecochran76. Priority normal.
State CLOSED. Ticket state DONE. Branch fix/tab-format-enable-defaults.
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

Merged as 422a4b39 (PR888), deployed as release 0.22.0.dev48-422a4b39 and
accepted on the working controller. Evidence: docs/dev/evidence/plan0292/deployment.json.

## Review | 2026-12-16

PR888 same-session review, six findings, all addressed with red/green tests.
1 Changing one setting on an inheriting session dropped the shared look: the
workspace now keeps the shared settings it showed. 2 A tab linked into several
sessions could select another session: the caller's session is kept while it
still holds the tab; several other holders is reported as ambiguous. 3 Reset
fell back to another workspace's look: a withdrawn choice is recorded as empty.
4 Older state has no configure order: only a single configured workspace is
taken as the choice; the working controller has exactly one. 5 Global
customization was judged by value for all settings: explicit global settings are
now recorded and win per setting, so a global `legacy` can be expressed.
6 Reopening a saved session replayed its preferences as the newest choice:
replay no longer changes the shared choice.

## Validation | 2026-12-16

Base origin/main b43b969b. Interpreter: installed release dev48-3bc9948a python
with PYTHONPATH=src:tests. Focused formatter, policy and session CLI: 73 tests OK.
`discover -p 'test_tab*.py'` 314 tests OK on the final code (an earlier run of
the pre-review code had one clock-based test_tab_formatting flake).
`discover -p 'test_terminal*.py'` 56 tests, one error in
test_terminal_sessions saved launch defaults; that file then passed three times
in isolation, recorded as flaky under host load (load average above 20).
test_ci_scope OK. Read-only preview on the working controller state resolves
slate for workspace tmux-7cbd633a-132 and session `$132` for the caller pane.

## Deployment and acceptance | 2026-12-17

Prefix /home/ecochran76/.local/share/codex-wake/releases/0.22.0.dev48-422a4b39
built from `git archive 422a4b39`; runtime files match source, 31 dependency
versions unchanged. Installed checks: 59 tests OK. Guarded activation replaced
9 launchers, the controller and the tab monitor; 25 agent processes and 29 panes
preserved, supervisor untouched, no rollback. Acceptance: bare
`codex-wake tabs format enable` from a pane whose TMUX still named session 1
applied to workspace tmux-7cbd633a-132 with preset slate; five of its six tabs
show the `CC` badge, the sixth runs no agent.
