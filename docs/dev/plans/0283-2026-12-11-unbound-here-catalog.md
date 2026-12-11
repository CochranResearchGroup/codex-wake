# P283 | Current tab absent from an older recovery pin

Work item LOCAL-P283. Owner primary. Priority high. State DONE (merged and deployed0e992fe6).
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
Initial source qualification completed; subsequent operator authorization covers review, merge and deployment.

## Source outcome

Source03e73018. Pin predates current botswarma tab; no matching saved conversation
in that pin. Native catalog has one exact-cwd conversation. Read-only selection
replay matches the operator-provided UUID at13:botswarma-sdk without launch/move.
Current local tab count and catalog uniqueness are both required; matching old
bindings retain authority. Exact native store/thread/cwd/provider proof precedes
candidate construction; registered selected build bytes and resume capability
are checked, without version comparison. Revalidate again before effects.

Five final package regressions PASS1.774s,438source files match; includes real
--here --preview CLI in disposable tmux, duplicate conversation and peer-tab holds,
and unsupported capability. Earlier18affected PASS is precursor evidence. First
package CLI run caught wrong snapshot PID field; failed logs retained, corrected
at real CLI seam. Busy native catalog changed during first live read; one bounded
fresh-page retry succeeded. No retry loop or newest-session guess introduced.

At initial qualification integration/deployment/native launch acceptance were pending. Validation.json
owns source-specific counts and limits. Clean published branch preserves custody;
release task checkout after exact remote readback. Existing pin and all operator
tabs preserved. Next release requires review/native launch acceptance.

## Reviewed deployment

PR862 merged0e992fe6. Standards missing-native-home traceback reproduced and fixed;
Spec no independent accepted gap. Native6PASS10.046s: actual --here finds exact
conversation absent from old pin and resumes into original tab; names/count
unchanged, one client; read-only repeat selection and binding recognition. Zero
provider calls/owned leftovers. Merged installed21PASS9.246s;438files/33unchanged
dependency pins verified. Hosted CI skipped, local Linux/WSL Python3.12 only.

First two activation attempts automatically rolled back when a broad native
census saw process exits, with no demonstrated pane change. Original exit causes
remain unestablished. Independent read-only observation found Scrapaper recycling
isolated app-server helpers outside Wake. Final adapter excludes only those
positively identified service/home/role helpers without pane ancestry, preserves
all other native processes and verifies the external service MainPID unchanged.
Final25protected native processes/34panes preserved. Four Wake services healthy;
installed read-only API selection matches expected13:botswarma-sdk. No live
operator restore, native upgrade/restart, settings write or unrelated-service
restart. deployment.json owns sanitized receipt; private checkpoint retains all
attempts, rollback links/unit backups and exact adapter hash. Unrelated dirty
P276 and concurrent glossary work retained. Task checkout released after custody.
