# P291 | Claude Code tab recognition

Work item LOCAL-P291. Owner primary / ecochran76. Priority normal.
State OPEN. Ticket state IN_PROGRESS. Branch feat/claude-tab-recognition.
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
prompting, lifecycle, reattach or workspace recovery (Claude tabs remain
`noncoding` there); nested-harness disambiguation; installation on the working
account. One serial lane, WIP1.
Definition of done: red/green public tests, focused tab suites pass, docs
updated, reviewed merge. Deployment is a separate authorization.

## Current State

Implemented and locally validated on the branch, uncommitted pending operator
review. Red observed first (`unknown` harness, `CLAUDE` fallback label); both
new tests green. A live Claude Code pane on the working host observes
`claude` / present and renders `CC`. Remaining: commit/PR, review, and a
separately authorized install before the running monitor shows the badge.
Known limit: a Claude pane whose descendants include a `codex` or `grok`
process still summarizes as `mixed`, as any two harnesses in one pane do.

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
