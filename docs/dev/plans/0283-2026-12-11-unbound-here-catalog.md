# P283 | Current tab absent from an older recovery pin

Work item LOCAL-P283. Owner primary. Priority high. State IN_PROGRESS.
Branch fix/restore-here-unbound-catalog. Dependencies P282 integrated.
One isolated lane; preserve primary and unrelated worktrees. Checkout lifetime
until published clean source checkpoint, then normal removal after remote custody.
Problem: --here never reaches the current native catalog when the active pin
predates this tab. Outcome: uniquely identified native session recoverable into
its invoking local tab, with exact store/thread proof and current build capability.
No version gate. Never choose newest blindly among sessions/tabs sharing cwd.
Seam: public select_current plus reconcile_selection, real tmux/SQLite/Unix RPC.
Acceptance: stale pin in unrelated cwd + one current tab + one exact catalog
conversation selects correctly; duplicate sessions or same-cwd peer tabs hold;
existing bound assignments retain authority; preview no launch/move/config effect.
Source qualification only; integration/deployment require separate evidence.
