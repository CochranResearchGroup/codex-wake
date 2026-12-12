# P288 | Persistent scheduler recovery

Work item LOCAL-P288. Owner primary. Priority critical. State BLOCKED.
Branch fix/persistent-scheduler-recovery. Work state BLOCKED. WIP1.
Problem: enabled recurring spam monitor stopped progressing after its supervisor
exited cleanly; upgrades preserved inactivity without verifying schedule demand.
Outcome: enabled persistent schedules drive independent bounded recovery, while
explicit stop and bounded maintenance remain authoritative.

## Current State

Operator confirmed Q1–Q6 and final contract in chat. Existing private symptom
probe fails consistently (inactive supervisor); this is dependency evidence, not
sufficient regression coverage. Original stop sender remains unknown. Prior4pm
recipient_ownership_unknown is a separate defect, not authorization to rebind.
Primary dirty glossary/P276 preserved in original checkout; isolated lane used.
One bounded worker owns new recovery module/tests; primary owns CLI, service
wiring, integration regression and reconciliation. No duplicate exploration.

## Contract and acceptance

- Enabled persistent schedules require progressing scheduling unless a durable
  explicit stop or maintenance hold applies. Raw process inactivity is not stop
  intent. Schedule cancellation and identity/account gates remain authoritative.
- Independent native timer checks60s; two failed observations admit recovery.
  At most3unsuccessful attempts, then visible escalation until explicit rearm.
  Startup/process presence alone cannot prove recovered poll progress.
- Default maintenance15min; explicit bounded extension. Expiry/health require
  existing qualified time authority; uncertainty pauses time-dependent effects.
- Upgrade/reboot recovery must retain desired state and local incident receipts.
  Watchdog independent of supervisor; no duplicate schedulers or one-shot chains.
- Durable local notices survive Slack failure. Monitor-specific Slack#website
  routing must be explicitly configured; failures do not block core recovery.
- Public regression: enabled schedule -> clean stop -> preserved inactive upgrade
  -> due occurrence missing -> bounded recovery -> fresh completed poll/occurrence.
  Also stop/maintenance, stalled-alive, reboot and identity-held later evaluation.

## Execution and bounds

1. Record authority/design; test actual public lifecycle seam red.
2. One vertical recovery slice at a time; focus tests then adjacent suites.
3. Primary adjudicates one Standards+Spec review, fixes accepted blockers.
4. Source qualification and integration receipts; working-host deployment only
   after exact package/native qualification under existing release policy.
No paid hostedCI, native-client restart, account rebind, broad service restart,
provider/model test dispatch, new ban/filter edits or monitor cursor advance.

## Definition of done

Regression chain and adjacent checks pass; durable desired state, maintenance,
watchdog/notification and upgrade acceptance wired through supported interfaces.
Source, installed and actual field recovery proof reported separately. Any remaining
runtime installation gate stays explicit. One live-effect recovery never stands
in for durable source proof. No memory write (monitor-session boundary).

## Source progress and remaining gate

Core/wiring/notifier source implemented; supported supervisor upgrade enables
independent timer and retains explicit stop; verify requires completed poll evidence.
Install --no-start remains staging, never activation. Public source chain and
22focused checks plus19recurring checks pass; broad supervisor suite passes before
last safety additions, final run pending. Source proof does not exercise native
systemd/updater/reboot. Separate Linux test UID1017 manager inactive; sudo unavailable.
State remains OPEN / BLOCKED for native qualification and actual alert binding,
not merge-ready. Draft PR retains concrete source and restart-safe next action.
Existing installed supervisor started without installing candidate; native schedule
readback armed/ready,nextmidnight. Review cursor unchanged. See source note.
Checkout lifecycle: retained until draft PR custody, then retire if all unique inputs
are committed. Recreate same branch/worktree for native qualification when available.

Final aggregate:46tests/45pass/1failure (existing consolidation fixture timed out
on root-local setup-error receipt); earlier43pass and unchanged baseline pass
retained. Timing/qualification variability unresolved; keep draft blocked.
Focused22/recurring19 and static/contract checks pass. No installation or merge.

## Remote custody

Draft PR871 source54cfe056. Wheel source parity430Python files; wheel-focused
22tests pass (see private wheel receipt). State BLOCKED until native acceptance,
aggregate fixture resolution and real notice-route qualification. No candidate
installed; existing scheduler availability restored separately. Checkout retired
after remote custody; reuse fix/persistent-scheduler-recovery for next packet.

## Review/merge/deploy continuation

Operator explicitly authorized review, merge and deploy. Integrated current main
and reconciled concurrent plan0287 ownership by moving this lane to0288.
Independent Standards+Spec review accepted two P1 findings: slow-root cadence
false restart and pre-upgrade receipt false acceptance. Both reproduced red;
fixed with per-root freshness waiting and durable activation watermark plus
candidate-build digest and actual upgrade restart.16core checks green;48full
supervisor checks green45.182s, including consolidation qualification after
atomic fixture setup and separated crash/timeout windows. Previous failures
retained, not relabeled. Native Linux test UID1017 manager remains inactive and
sudo unavailable; alternate wsl-test route returned vsock accept timeout110.
Technical access question pending; no merge/deploy before native acceptance.
