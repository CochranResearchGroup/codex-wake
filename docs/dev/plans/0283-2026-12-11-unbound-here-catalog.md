# P283 | Current tab absent from an older recovery pin

Work item LOCAL-P283. Owner primary. Priority high. State DONE (source qualification only).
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

Not integrated/deployed; no real-native launch acceptance claimed. Validation.json
owns source-specific counts and limits. Clean published branch preserves custody;
release task checkout after exact remote readback. Existing pin and all operator
tabs preserved. Next release requires review/native launch acceptance.
