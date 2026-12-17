# P291 | Claude Code tab recognition

Work item LOCAL-P291. Owner primary / ecochran76. Priority normal.
State CLOSED. Ticket state DONE. Branch feat/claude-tab-recognition.
Problem: the tab formatter shows a tab running Claude Code as a plain shell.
The observer matched image basenames `codex`/`grok`; Claude Code's native
installer runs `.../claude/versions/<version>`, so nothing matched. First slice
of making Wake less Codex-specific.
Scope: recognize Claude Code panes (native versioned install, `claude` image,
npm launcher, Windows `claude.exe`); show a `CC` type badge in legacy, compact
and preset rendering; keep harness recognition and badge facts in one catalog
(`harness_catalog.py`) consumed by observation and projection.
Acceptance: a real process running from `claude/versions/<version>` observes
harness `claude`, session present; unrelated `versions/` images and node scripts
do not; projection renders `CC` with a distinct preset accent; existing Codex,
Grok and SSH observations are unchanged. Seam: public `TabTraits.observe_window`
and `tab_format_projection.project`.
Non-goals: Claude activity, health, profile, model, conversation binding,
prompting, lifecycle, reattach or conversation recovery. Saved Claude tabs keep
the ordinary layout-only restore of a plain tab. One serial lane, WIP1.
Intended side effect: a Claude pane now observes session presence `present`
rather than `absent`, so saved views/rules keyed on presence or harness select
it differently. The working controller had no views, groups or rules at review.
Definition of done: red/green public tests, focused tab suites pass, docs
updated, reviewed merge. Deployment is a separate authorization.

## Current State

DEPLOYED 0.22.0.dev48-3bc9948a from merged PR886. 442 runtime files match the
merged source; 31 dependency versions preserved; 124 installed tests pass.
Guarded activation moved 9 launchers, controller and tab monitor; supervisor,
watchdog and connector untouched; 24 agent and 28 pane processes preserved; no
rollback. The running monitor observes 5 Claude tabs as harness `claude`.
The badge is not yet visible on them: they are in workspace tmux-7cbd633a-132,
whose formatting custody is `stale namespace` and needs the operator's explicit
`tabs format enable`. That was not performed. See evidence/plan0291/deployment.json.

## Review | 2026-12-16

PR886 same-session review, four findings, all addressed before merge.
1 Roster restore held Claude tabs instead of the previous layout-only restore:
fixed through catalog `conversation_restore`; red/green on `LocalRecovery.reconcile`.
2 A Codex/Grok pane running Claude as a tool became `mixed`: the outermost
recognized harness now owns the pane; sibling harnesses remain `mixed`.
3 npm launcher match assumed the package path in argv[1]: now scans past node
options and accepts the rewritten `claude` process title. No npm-installed
Claude was available, so that path is covered by worked examples only.
4 Presence change affects selectors: documented above as intended.

## Validation | 2026-12-16

Base origin/main 2c84621a, working tree uncommitted. Interpreter: installed
release dev48-2e6948ac python with PYTHONPATH=src:tests (worktree source).
Focused: `unittest test_tab_traits test_tab_format_projection
test_tab_organization_policy test_environment_roster` 27 tests OK; test_ci_scope OK.
Presubmit-style: `unittest discover -s tests -p 'test_tab*.py'` 307 tests, three
runs each with one failure in a different real-tmux clock/lease test
(test_tab_format_monitor x2, test_tab_format_process_budget x1); first failures
preserved here as flaky. A/B of those three files, four runs with the change and
four without: 51 tests OK every time. Host load average was about 23. No test
that failed exercises harness classification. Not run: full repository suite,
installed-package acceptance, psmux/Windows native observation of claude.exe.

## Validation after review fixes | 2026-12-16

Same interpreter and PYTHONPATH. Focused 49 tests OK (traits, projection,
organization policy, roster, restore selection/current views/volatile title).
`discover -p 'test_tab*.py'` 308 tests, one failure in a fourth different
clock-based test_tab_format_monitor case; that file passes in isolation.
`discover -p 'test_restore*.py'` 51 tests, one error:
test_restore_here_catalog explicit current-tab correction, KeyError
`recovery_association`. It errors identically on unmodified origin/main
2c84621a, so it is pre-existing and outside this change; not fixed here.
