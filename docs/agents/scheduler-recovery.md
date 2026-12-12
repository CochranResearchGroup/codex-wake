# Persistent scheduler availability

LOCAL-P288 / ADR0012. Scheduler availability and native recipient authorization
are separate. A successful installation or an active PID is not proof that
recurring schedules are being evaluated.

## Supported lifecycle

`codex-wake supervisor install` installs the supervisor and an independent native
watchdog service/timer. The timer runs every60seconds and at boot. An enabled
registered root with an enabled schedule supplies recovery demand. Existing
running intent (including absent legacy desired-state files) is honored even if
the OS process was inactive. Explicit stop and maintenance intent are preserved.

Use `codex-wake supervisor upgrade` after changing installed executables. It
rewrites/enables the watchdog and honors durable intent rather than copying
accidental process inactivity. It does not reset escalation attempts or rearm
an explicit stop. Use `codex-wake supervisor verify --json` as the post-upgrade
progress gate. Upgrade persists a pre-activation watermark and explicitly restarts
the selected supervisor build. Verification requires each completed poll to be
newer than that watermark and to carry the expected build digest. Its nonzero result is a release/readiness failure, not evidence
that active schedules have been restored. Run it after a normal completed poll.

`install --no-start` is staging only: it writes definitions without enabling
anything. It is not an upgrade activation/acceptance operation. Do not deploy
new watchdog definitions by staging alone or claim healthy from `systemctl` only.

`supervisor stop` records a durable stop before disabling the supervisor. The
watchdog remains installed and observes that stop without restarting it. Explicit
`supervisor start` rearms bounded recovery and enables both units. Uninstall also
disables/removes the watchdog units. If state is malformed, watchdog fails closed;
operator stop still attempts to stop the OS service without overwriting evidence.

`supervisor maintenance --seconds 900` records a hold without stopping or
interrupting active work. Omit seconds for15minutes; extensions are explicit and
bounded to15minutes from each new qualified observation. A maintenance command
cannot silently replace an existing explicit stop. Use supported start to rearm.
After the hold, running intent resumes only when the qualified time lower bound
establishes expiry. A time-service/client failure holds these effects.

## Recovery and evidence

Two failed watchdog observations admit a restart of the exact configured
supervisor unit. Attempts are persisted before effects and limited to3. Process
startup alone never clears the incident. Fresh completed per-root supervisor
polls must advance; backwards, stale, future, wrong-root and failed/skipped polls
do not prove recovery. Roots needing uncertain-operation reconciliation remain
held. Other recoverable roots can continue; no account rebind, native delivery
retry, budget reset, emergency-control release or schedule replacement occurs.

`supervisor status --json` includes the durable recovery state. Status is in
`recovery.json`, with private lock and separate per-incident receipts under
`recovery-incidents/` in the configured supervisor state directory. Root monitor
receipts and original schedule/occurrence IDs remain unchanged. Unknown restart
outcomes consume an attempt; a later GET/readback of actual polls reconciles them.

## Optional delivery adapter

Create an owner-only regular `recovery-notices.json` in that state directory:

```json
{"argv":["/absolute/path/to/authorized-receipts-adapter"]}
```

The configured executable receives one bounded JSON event on stdin, never shell
text or secrets in arguments. It must use `incident_id` plus `reason` as a stable
idempotency key. For the SoyLei monitor, configure the existing authorized Slack
Receipts bot route to SoyLei#website; do not substitute user auth or another tenant.
Credentials and routing belong in the adapter's private operator configuration.

The executable must finish within15seconds with JSON `status` equal to `sent`,
`accepted` or `already_sent`, and optional bounded `id`/`ts`. Local receipts retain
only these fields. An attempted delivery is persisted as `outcome_unknown` before
I/O. A timeout, error or crash is never automatically resent. Reconcile by the
original stable action key before any authorized retry. Delivery failure does
not prevent scheduler recovery. Missing adapter means local incident only and
must be reported as absent external alert coverage, not successful Slack delivery.

## Qualification boundary

Source tests use real local schedules/monitor receipts and injected native
service-manager/time/notice boundaries, with zero model/provider dispatch. They
do not constitute actual systemd restart, reboot, installed updater, or Slack
acceptance. Before working-host installation, use the existing separate Linux test
user or disposable WSL installation to exercise clean stop, boot, enabled-schedule
recovery, persisted stop/maintenance, stale-alive polling and upgrade/rollback.
Verify native process/resource custody and service progress after each effect.
