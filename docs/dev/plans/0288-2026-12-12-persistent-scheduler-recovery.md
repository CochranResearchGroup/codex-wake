# P288 | Persistent scheduler recovery

Work item LOCAL-P288. Owner primary. Priority critical. State OPEN.
Branch fix/persistent-scheduler-recovery. Work state integration-ready. WIP1.
PR871. Operator explicitly authorized review, merge and deployment.

## Current State

Source and installed native scheduler lifecycle qualified in disposable wsl-test
as its ordinary UID1000, using the existing qualified StableTime client. Actual
watchdog recovered clean-stop and stalled-live-process cases. Post-restart
completed polls cleared incidents; stop, maintenance, expiry, native unit startup,
upgrade and previous complete-package rollback passed. Native history/ownership/
reconnect checks passed with zero model inference. No owned processes remain.
Working-account activation remains pending exact merged-main artifact and guards.

## Contract and acceptance

- Enabled persistent schedules require progressing scheduling unless durable
  explicit stop or bounded maintenance applies; process inactivity is not intent.
- Independent60s native timer; two failed qualified observations admit recovery;
  max3 unsuccessful attempts before escalation. Startup/PID is not recovery proof.
- Maintenance defaults15min, explicit extensions bounded900s. Qualified time
  determines expiry and freshness; no WSL guest-clock substitution.
- Upgrade/restart retain intent and incident history. Activation verification
  requires newer completed root polls after its watermark and expected build.
- Local incidents survive Slack failure; private SoyLei#website bot adapter uses
  occurrence-specific incident/reason keys and retains uncertain sends without retry.
- Preserve account/recipient identity, grants, budgets, stop latches, uncertain
  operations, existing schedule IDs, overlap/missed policy and full-review cursor.

## Scope and non-goals

One bounded recovery implementation and release. No native Codex binary update,
working client restart, account rebind, paid hostedCI, filter/ban edits, monitor
cursor advancement or memory write. Primary dirty glossary/P276 remain preserved.

## Evidence and limits

See docs/dev/evidence/plan0288/validation.json and source note.48supervisor and
19recurring source tests pass after integrating main8cb98a30. Native exact-wheel
lifecycle and history tests use isolated synthetic state and real systemd units.
Source review corrected slow-root false restarts and pre-upgrade acceptance.
Native aggregate additionally exposed reliance on ambient PATH in the existing
consolidation test. Minimal-PATH reproduction fails; fixture now supplies its
exact sibling CLI. Failed receipts and corrected results are retained.
No whole-distro reboot or production fault injection: native unit startup and
persistent enablement were exercised while unrelated WSL services stayed running.
The original clean-stop sender remains unknown; recipient ownership is separate.

## Definition of done / next action

Passing local and native evidence; reviewed merged source; exact remote-main
package activated through supported supervisor upgrade with rollback; independent
completed-poll/build, calendar, protected-process and bot readbacks. Then record
release, close this plan and remove the clean task checkout after verified custody.
Memory disposition forbidden by the standing monitor-session boundary.
