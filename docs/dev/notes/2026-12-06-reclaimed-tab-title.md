# Reclaimed tab title

The operator reported that a recurring wake appeared in a separate tab instead
of reusing the idle named shell. Inspection of the exact resume receipt showed
successful position reclamation, but the displaced shell kept the saved name
while the resumed conversation received a `-restored` name. Name allocation
preceded the position swap and was never reconciled afterward.

On confirmed reclamation of the matching named shell, transfer its saved title
to the resumed conversation and give the preserved shell a collision-safe
`-preserved-shell` title. Keep fallback naming for occupied or ambiguous tabs.
The shell process and window identities remain intact. GLOSSARY.md records the
current behavior; the closed startup-recovery plan remains historical evidence.

## Validation

Seam: `launch_placed` against a private real tmux server. It verifies visible
placement and titles plus preserved shell/window identity. It does not prove
installed supervisor behavior or native conversation attachment.

Red command, before implementation:
`PYTHONPATH=src:tests python3 -m unittest test_wake_live_restore.LiveWakeRestoreTests.test_placement_reclaims_idle_shell_and_appends_when_slot_is_occupied -v`

Result: two failures, expected `wk-grok`, actual `wk-grok-restored`, for original
and moved positions. The occupied case passed. The same command passed after
implementation.

Broader green command (using the installed release interpreter for dependencies,
with this checkout's source selected by PYTHONPATH):
`PYTHONPATH=src:tests /home/ecochran76/.local/share/codex-wake/releases/0.22.0.dev44-fa94c888/bin/python -m unittest test_wake_live_restore test_tab_recovery_restored_slots test_wake_mode_runtime -q`

Result: 28 tests passed. The initial broader run with bare python lacked
websockets and failed six checks; it is not a passing receipt. `git diff --check`
passed. Source baseline: fa94c888. No working-host installation, live tab
mutation, recurring-schedule change, or wake dispatch was performed.

Owner: primary agent; lane: fix/reclaim-saved-shell-tab. The isolated checkout
protects unrelated dirty primary-checkout work. Retain through source review;
cleanup after integration and verified remote custody. Next gate is review and
isolated package qualification before any separately authorized installation.
Memory disposition: forbidden; no memory update requested.

## Adoption | 2026-12-17

Rebased without conflict onto origin/main 1a74dbb2. Red confirmed again with
main's wake_restore_placement.py (two failures); green with the change:
test_wake_live_restore, test_tab_recovery_restored_slots and
test_wake_mode_runtime, 35 tests OK, interpreter release dev48-422a4b39.
