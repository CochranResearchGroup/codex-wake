# Stale shell titles block detached Wake recovery

The controlled operator-tab test was a failure: its wake was accepted before
detachment, its guard failed on candidate inventory, and attachment-only recovery
then failed with live_recipient_ownership_unverified. Operator manually restored
the frontend. Do not use a working operator session for another reproduction.
Private original journals retain effects, one accepted send and failed recovery.

A deterministic installed-dev48 regression reproduces the recovery error at
LiveWakeRestorer.prepare when complete inventory contains a stale title candidate
on a positively idle shell. Current presence, saved binding and restoration code
treat any candidate list as competing ownership, even without a native client.

The correction collects foreground-shell metadata and reuses existing placement
qualification: owned sleeping foreground shell, no children, no copy/alternate
mode or linked window, no native process birth. Only that positive evidence
excludes a not_codex title candidate. Missing/ambiguous client evidence alone
never qualifies. Possible live clients and incomplete snapshots remain held.
Placement retains its separate current checks before any effect.

Installed dev48 red: PYTHONPATH=tests <installed-python> -m unittest
test_wake_live_restore.LiveWakeRestoreTests.test_stale_shell_title_does_not_block_exact_saved_restore
failed with live_recipient_ownership_unverified. Source correction passes the
same regression and negative controls. A real isolated tmux bash shell generated
the stale candidate and passed existing process qualification; owned server was
removed in finally, zero provider calls. This is not real Codex detached-resume
or installed-release proof. Selected local suite results are in the PR.

No source installation or persistent-monitor changes performed. The separate
manual resume profile registration belongs to the earlier private diagnostic
receipt; it did not repair scheduler discovery. Attention new_action permission
and shared-supervisor uncertain outcomes remain separate boundaries.

Memory disposition: forbidden; user prohibited memory writes.

## Review continuation: native identity reuse

Disposable UID1017 native acceptance restored the exact saved conversation from
a positively idle stale-title shell, then exposed a second refusal on repeated
preparation: the frontend emitted identity_matched while LiveWakeRestorer accepted
only metadata_matched. Mode presence already accepts both. A focused regression
reproduced live_recipient_ownership_unverified (one error, 0.009s); accepting both
qualified binding kinds with unchanged single-attachment/process revalidation
passed the same regression (0.007s). No live operator client was detached.

The opt-in session_resume_native_acceptance harness now covers that journey.
It uses a private owned Wake root, supported session-id title wiring, stable open
intent reconciliation, and a synthetic home outside the OS temporary directory.
Earlier fixture failures and the native repeated-prepare failure remain private.
Exact candidate native and service/package acceptance are pending at this point;
this source review does not authorize claiming working-host installation.

## Disposable qualification accepted

Runtime source21d74c0f matches431Python files in the exact wheel and both isolated
installations. Wheel SHA256:
c93b2d49af4d86e3cd0dc1c4f27adb2b4d98054e426a3a35d85cfef245f5ef2b.
The93affected tests pass80.873s. UID1017 real native0.177.4 acceptance passes66.719s:
exact saved thread restored to original tab index, displaced idle shell retained,
second client/history/name unchanged, repeated preparation and open reuse, no
duplicate client or model request. Two scripted localhost responses seed history;
zero external inference, final UID1017 process census empty.

Disposable wsl-test UID1000 exercised public supervisor install/upgrade/verify:
baseline181043a9, candidate, explicit failed-start (exit71), supported baseline
rollback, then candidate. Each healthy phase has fresh completed root-bound polls
and exact executable path readback. Real user units and watchdog/timer were
disabled/removed; final owned service PIDs zero. StableTime reports authenticated
UTC in that environment. Synthetic future schedule supplied demand only; no live
calendar or provider operation. Earlier failed fixture receipts remain retained.

These are Wake Python/service and selected native restoration checks, not a new
native daemon package upgrade, all-profile migration, whole-WSL reboot, or live
monitor delivery test. No native binary replacement is part of this release.
Working-host activation remains a distinct operator-authorized next step.

## Operator-authorized activation

PR883 merged2e6948ac. Fresh remote-main runtime matches the qualified wheel.
Working prefix0.22.0.dev48-2e6948ac uses the exact qualified dependency versions;
pip check,431source-file hashes, four installed regression tests and real MCP
initialize/557-tool catalog pass. Supported supervisor upgrade activated the
new executable and watchdog with fresh post-upgrade completed scheduling polls.
Nine existing launchers and the existing final effective service override were
updated; older override history and resource limits were preserved.

The exact operator client remained attached with unchanged process generation.
Goal controller was not restarted; existing MCP/controller processes retain
their earlier installation until managed refresh.21of23 pre-observed native PIDs
remain; two exited without attributable cause, not proof of a native restart.
The native binary was not replaced. The held monitor schedule and both profile
registries have identical before/after hashes. Schedule state remains attention,
revision7: this deployment does not rearm it or claim monitor delivery acceptance.
No customer mail, moderation, provider or spam-review cursor effect was requested
or performed. Private checkpoint and deployment receipt retain the next boundary.
