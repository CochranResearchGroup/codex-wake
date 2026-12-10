# Scheduled stored-session authority — issue847

State: OPEN
Owner: primary.
Validation: deployed and verified; actual scheduled arrival pending.
Scope: align recurring reopen_live restoration with PR833 exact native-store
recovery authority after reboot/remount/provider-login changes. Non-goals: live
repinning, cadence changes, expired-wake replay, provider login, installation,
and root-cause claims for the earlier generic ownership-observation outage.

Acceptance: schedule restoration inspection accepts historical device/login
changes; exact saved resume retains namespace/home/root/profile guards, busy-state
hold and one-launch idempotence. Different native home still blocks before launch.
Legacy persisted identity records remain readable without rewriting their history.

## Current State

Deployed and verified, with actual scheduled arrival still pending as recorded
by the upstream packet. Source/deployment receipts and scope below are preserved.

## Diagnosis and tests

Baseline e2e8ca7d. Public schedule test on unchanged implementation failed in1.618s:
expected configured, actual blocked. Full resume-owner regression on baseline also
failed because stale generation masked the busy-state check. The baseline file
was restored from git for this run and candidate bytes restored in a finally block.
No production state was modified by these tests.

Ranked explanations were filesystem generation veto, cache keyed to old generation,
missing account evidence, and a separate earlier ownership failure. Read-only
installed probes confirmed the first two boundaries and actual changed provider
fingerprint. PR833 operator authority makes exact native store contents decisive,
so ignoring only a stat mismatch or blindly repinning is insufficient.

Fix removes both historical vetoes and the pre-resume provider-binding prerequisite;
compares stable native conversation/harness/namespace/home/project before launch.
Home path, ownership, canonical path, profile digest, native busy/unknown states,
permission checks and durable resume journal remain. Provider status now explicitly
reports not_required_for_stored_session rather than claiming a cached login match.
No new persisted schema; old optional provider fingerprint fields remain accepted.

Tests: public register/bind/show seam and durable resume-owner path, with synthetic
native/terminal boundaries. Different native-store regression holds before terminal
commands. Read-only production qualification accepts the existing exact conversation
with candidate source, without repinning, launch, prompt or schedule mutation.
This is not installed-runtime delivery acceptance.

## Custody

Branch fix/scheduled-store-authority. Dedicated checkout protects the unrelated
primary and old tab-title lane. Retain through review/package qualification; next
review after source PR disposition, cleanup after remote custody and paused lane.
Memory disposition forbidden: no explicit memory update request.

## Source validation receipt

`PYTHONPATH=src:tests /home/ecochran76/.local/share/codex-wake/releases/0.22.0.dev45-2bbbbd4d/bin/python -B -m unittest test_wake_live_restore test_wake_mode_runtime test_recurring_schedules test_agent_resume -q`
passed55 checks in22.866s. Python3.12 installed dependencies with candidate checkout
source; native/terminal boundaries are synthetic in the unit/integration lane.
Focused restore module14 checks passed3.759s. `python scripts/check_policy_wiring.py`
PASS and `git diff --check` PASS. Pinned Ruff unavailable in installed interpreter;
no ruff/uv/uvx command present. Python3.11, full suite and installed-package
qualification not run. Hosted CI skipped per cost policy. No debug instrumentation.

Primary source review: all three former veto sites corrected, legacy records
accepted without rewriting, selected-home comparison explicit, provider reporting
no longer claims cached_match. Different native home/busy/unknown/profile drift
controls retained. Remaining gate: exact package acceptance and separately scoped
working-host rollout plus supported attention recovery. Earlier ownership outage
retains explicit uncertainty; do not describe it as fixed by this patch.

## Deployment and bounded recovery finding

PR848 merged14a2d50b; exact wheel qualified under Linux UID1017:55checks in91.174s,
421source hashes match and real native/tmux close/resume passed14.591s with two
loopback fixture responses, no external inference. Pinned Ruff0.14.2 now available
via existing Homebrew uv; undefined-name checks pass. Test-created orphan tmux
server was identified and stopped under its owning test UID; final census empty.
Initial test setup permission failures preserved privately; no production effects.
CLI and supervisor activated14a2d50b, native daemon unchanged; retained CLI links
and exact prior supervisor override provide rollback. Fresh installed read-only
inspection verifies the production stored identity. Older MCP process still uses
old code and reports historical vetoes; it is not current-worker evidence.

Supported identical-request revision5→6 was immediately re-held by an old revision5
occurrence. New regression reproduces attention instead of enabled after explicit
revision. Guard hard-failure latching by occurrence revision; continue reconciling
old deliveries/uncertainty and preserving their history. New-revision failures still
hold normally. No direct schedule-file edits, expired wake replay or cadence change.

## Authorized deployment closeout

Operator requested review, merge and deploy. PR848 merged at14a2d50b; PR849
fixed a second regression where historical occurrence errors relatched a newly
revised schedule. Final deployed source1e19726c434d21dd156fdbf04584dcd1dd8b6dae.
Both Standards and Spec reviews returned0blocking findings. Installed package
qualified under separate UID1017:56tests PASS117.630s and real native/tmux
journey PASS30.54s. All421 Python source hashes match merged source.

CLI and supervisor use immutable release0.22.0.dev45-1e19726c. Only the wake
supervisor restarted; native Codex unchanged. Supported identical-request recovery
produced revision7, armed/ready/configured, same six-daily Chicago cadence and
conversation. Next regular due2026-12-10T18:00:00Z. Latest-only current occurrence
is pending recipient_busy; actual arrival and spam review are not proven yet.
Historical failures, expired slots and full-review cursor preserved. No repinning.

Long-lived MCP still loads the old package and gives stale restoration inspection;
fresh installed-process readback proves current worker readiness. No shared native
restart attempted. Local Python3.12 tests and native fixture ran on the same Linux
kernel; Python3.11/other hosts not qualified. Hosted CI skipped per operator policy.
Private rollback and complete receipts retained outside Git. Sanitized receipt:
evidence/plan0279/deployment.json. Memory forbidden: no update authorized.
