# Standalone release updates

Wake owns its release directories and native services. Fleet can invoke the
same commands or supply a version pin and activation window. PostgreSQL,
Tailscale, host service identities and credential rotation remain separate.

After installing a lifecycle-capable Linux pair, run the packaged
`share/lifecycle/configure_linux_lifecycle.sh TAG hub|spoke|hub,spoke CHANNEL`
as the installation owner. This enables startup and daily checks with
installation jitter. Application stays disabled. The timer polls maintenance
eligibility every fifteen minutes; downloads are reused after verification.
The Linux package includes its runtime, adapter and systemd units. For shell
access, add `~/.local/share/codex-wake/current/bin` and
`~/.local/share/codex-wake/bin` to PATH, or use their absolute paths.

The policy lives at `~/.config/codex-wake/lifecycle.json`. Its initial values
include the installation prefix, pinned public key, target, channel,
`checks_enabled:true`, `automatic_apply:false`, `service_manager:"systemd-user"`
and configured `roles`. Configure `maintenance_utc:[START_HOUR,END_HOUR]`
before opting into `automatic_apply:true`. UTC hours run from 0 through 24;
use one non-wrapping interval. Optional `fleet_pin` and `fleet_window_utc`
restrict activation further. Manual application can bypass the Wake automatic
application setting and its absent window; it still honors configured windows
and Fleet policy. Schedule decisions use qualified native time or StableTime
in WSL. A clock failure holds the dependent operation.

```sh
codex-wake lifecycle --config POLICY check
codex-wake lifecycle --config POLICY check --version EXACT_TAG
codex-wake lifecycle --config POLICY stage --version EXACT_TAG --directory VERIFIED_SET
codex-wake lifecycle --config POLICY apply --version EXACT_TAG --manual
codex-wake lifecycle --config POLICY status
codex-wake lifecycle --config POLICY reconcile
codex-wake lifecycle --config POLICY rollback --version PREVIOUS_TAG
```

The initial selected baseline must also be staged from its signed set before
it can serve as a rollback target. Existing staged contents must exactly match
the verified package. Both baseline and candidate must advertise supported
state-schema and peer-protocol compatibility in `share/wake-lifecycle.json`.
The first updater supports schema/protocol 1 and performs no state migration.
An older package without that contract requires explicit adoption and
qualification; it cannot become an automatic rollback baseline by assertion.

The lifecycle owner writes its activation journal before closing admission.
Hub mutating requests and complete spoke ticks hold shared admission locks.
An update closes new admission and waits up to `drain_timeout_seconds` (default
30, allowed 0–300 seconds) for existing requests or deliveries to finish.
The wait uses qualified time and a bounded retry count; it holds without
stopping services if work remains or time cannot be qualified. Maintenance
policy is rechecked after draining. The native adapter
also checks for additional service cgroup processes before stopping anything;
existing external Codex processes retain their old executable and continue.
The updater never terminates a Codex turn. A crashed updater leaves admission
closed until `reconcile` verifies the unchanged baseline or restores and
verifies the preceding release. Interruption during admission draining is
reconciled without stopping services or marking the unstarted candidate failed. A
second activation cannot overwrite an unfinished attempt.

Local verification checks the selected service executable and arguments,
PostgreSQL, hub resource metadata and spoke journal integrity. A candidate
failure restores the preceding complete package and records an exact failed
version hold. An explicit retry requires
`apply --version TAG --manual --retry-receipt ORIGINAL_FAILURE_RECEIPT_ID`.
A different newer eligible version does not inherit that hold. Peer
verification remains pending until connected checks succeed; local success
alone does not establish full network health.

A rollback target that is itself held cannot activate automatically. The
attempt stays pending; explicit `reconcile --retry-receipt FAILURE_ID` can
authorize that target. Successful verified retries clear its activation hold
while preserving the original failure receipt.

Other native service managers can implement the `commands` adapter with
argument vectors for `preflight`, `quiesce`, `stop`, `start`, `verify`, and
`resume`. Preflight receives the candidate version and returns JSON booleans
`compatible`, `rollback_safe`, `settings_complete`. Quiesce receives the
updater's durable lease ID and returns `{status:"quiescent",lease:ID}` only
when admission and in-flight custody are drained. Resume receives that same
ID and must be idempotent. Verify receives the selected version and returns
`local:true`, `state_compatible:true`, and `peer:"ready"|"pending"`. Commands
must not print credentials. An idle snapshot alone does not satisfy the
quiescence contract. Native Windows uses `current.json` selection rather than
a privileged directory symlink; its adapter qualification remains distinct.

Receipts and interrupted-attempt state are installation-local under
`PREFIX/lifecycle/`. Downloads and receipts persist across process exit.
Linux configuration installs `PREFIX/bin/codex-wake-lifecycle` outside the
candidate selection. Use that stable entrypoint for recovery. It reads the
durable attempt and runs reconciliation with the preceding verified package
before invoking the selected package. Scheduled startup and maintenance use
the same entrypoint, including when the candidate launcher cannot start.
GitHub outages preserve the running package. A signed withdrawal prevents
selection during update checks, while immutable artifacts remain available
for explicit qualified rollback.
