# P288 | Recovery contract and source implementation

LOCAL-P288/ADR0012. Baseline b7b314cfee8a740c5ef86e33f9dc4b4251aae3e6.
Primary Standards review: runtime/source proof boundaries, owned-state handling,
existing public interfaces and unrelated dirty custody checked. Spec review:
confirmed six operator decisions/final contract checked against source. Bounded
worker owned new core/tests, then reviewed primary wiring and reported3blockers:
private-state symlinks, uncertain notice provenance, and activation/qualification.
Primary accepted all: private owned regular fd reads; pending notice beforeI/O
and retained receipt; supported upgrade enables watchdog while staging-only
no-start explicitly does not. Runtime qualification remains an open gate, not
source fixture acceptance. Additional backwards-progress/root identity checks,
stop-even-if-state-invalid and persistent per-incident receipts applied.

The first public install regression fails with missing independent watchdog.
Core focused regressions fail before implementation, pass after; review negatives
also fail before guards. Actual registry, schedule store and monitor files used;
clock, native service manager and outbound delivery are injected boundaries.
One public command-chain test registers an enabled schedule, observes missing due
occurrence after stopped polling/staged definitions, admits bounded recovery,
uses real polling code to create exactly one stable occurrence, and accepts only
subsequent completed progress. This is source acceptance, not actual systemd,
reboot, native updater, account identity or Slack transport acceptance.

22 focused recovery/wiring/notifier tests pass14.763s. Recurring suite19pass28.823s.
Earlier43supervisor checks pass68.240s; final broadened run follows remaining
review corrections. One earlier consolidation fixture failed coordinator-restart
reason on a race; unchanged baseline independently passes43.405s and later complete
candidate supervisor suite passes. Initial system Python lacked websockets; final
checks use existing dependency-qualified Python with source path isolated.
Ruff fatal-name, policy wiring, generated command coverage/reference and diff
checks pass. HostedCI skipped per cost policy; no paid capacity requested.

Source0.22.0.dev46. No working-host package deployment. Separate codex-daemon-test
UID1017 user manager inactive; passwordless sudo unavailable, preventing native
service qualification here. Do not merge/release as field-ready or install on the
working account until the exact package passes Policy0006 native acceptance and
rollback/resource checks. Slack notice hook is source-qualified with a private
configured executable; actual SoyLei bot adapter binding/delivery is not claimed.

Availability recovery used only the existing installed0.22.0.dev45-9a7e457a
supervisor unit, under standing persistent-monitor authority. Independent readback
then reports revision7armed/monitorready, next06:00Z. Prior4pm occurrence failed,
recovered8pm marked skipped. Full-review cursor unchanged; no one-shot chain,
account rebind, new package or model/provider test dispatch by this source slice.
Identity-held delivery defect remains separate; original stop sender unresolved.

Checkout retained only while active qualification/PR custody remains; no containers.
Primary dirty GLOSSARY/P276 unchanged. Private receipts retain all failed/successful
runs and source/native proof limits. Memory disposition forbidden: this continuing
monitor session has no separate memory-update authority.

## Final validation boundary

Final broadened suite:46tests/45pass/1failure44.935s. The existing disposable
consolidation qualification timed out waiting for root-local setup-error health.
Earlier same candidate suite43pass68.240s, prior failure was a different retained
coordinator-restart reason assertion; unchanged baseline qualification passes.
This variability remains unresolved; no blanket all-green or merge-ready claim.
New focused recovery/wiring/notifier22checks pass14.763s and recurring19pass28.823s.
Fatal-name lint, policy wiring, unified contract and generated command checks pass.
Do not hide the failed aggregate check; investigate the qualification fixture using
retained failure receipts before moving the draft to ready. Native test-user and
actual Slack binding gates also remain open.
