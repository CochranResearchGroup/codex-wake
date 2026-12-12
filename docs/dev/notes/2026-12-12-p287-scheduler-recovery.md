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

## P288 native qualification continuation

Disposable wsl-test access succeeded with explicit user selection; ordinary
UID1000 has native systemd and its existing qualified StableTime client. Real
clean stop and SIGSTOP stalled-live recovery passed. Fresh completed build-bound
polls cleared incidents; durable stop, maintenance/expiry, service startup, exact
package upgrade and previous-package rollback passed. Two native clients kept
their conversation; three synthetic profile histories, reconnect, private locks
and failed native launch recovery passed. Zero model inference and no remaining
owned native processes. No shared distro reboot or working native binary update.

The broader aggregate exposed an existing fixture dependency: supervisor run
resolved its executable from ambient PATH. Its process log proves the missing
command, and minimal-PATH regression reproduces it. The harness now supplies the
exact interpreter-sibling CLI; production recovery modules are unchanged. Earlier
failed setup/timing receipts remain retained; maintenance expiry is tested against
qualified bounds and the existing observation cadence. Slack HTTP uses a flat
idempotency field, unlike MCP options; corrected route action9991 is sent, first
accepted check with missing key retained without resend. Integration/deployment
still requires exact remote-main artifact and guarded readbacks.

## P288 deployed outcome

PR871/09ea7f14 exact merged runtime deployed as dev46.443runtime files match;
24merged installed checks and48disposable aggregate checks pass. Supervisor
and native watchdog active/enabled; acceptance independently verifies fresh
expected-build completed polls.30protected native identities and unrelated
services preserved;9launchers changed, native binary unchanged. Calendar7 is
armed/ready with configured restoration; nextmidnight Chicago. Source/native
recovery proof does not prove the next recipient delivery. Prior failed/skipped
slots remain, cursor unchanged. Slack root9995/detail9996 mirrored. See
validation/deployment.json for evidence boundaries and failed fixture history.
Memory forbidden. Native fixture artifacts removed after private archive/census.
