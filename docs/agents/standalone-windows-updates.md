# Standalone Windows updates

Configure after installing the native spoke and pinning its release key:

```powershell
.\scripts\configure_windows_lifecycle.ps1 -InstallationRoot C:\Wake `
  -SpokeTask CodexWake-Spoke -UpdaterTask CodexWake-Update
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake -Operation check
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake -Operation status
```

Configuration enables startup checks and a native maintenance tick every fifteen
minutes. The shared engine performs a daily check with installation jitter;
manual `check` is immediate. Both tasks use the installation account with S4U
and limited run level. They do not elevate the updater. The Windows adapter
controls the exact configured spoke task through Task Scheduler COM and reads
only its managed worker identity/tree. Task ownership must permit this account
to control its own task; a permission failure blocks the operation rather than
changing global task, WMI or identity policy.

Application defaults off. To opt in when first configuring, supply
`-EnableAutomaticApply -MaintenanceStartUtc 2 -MaintenanceEndUtc 4`.
The increasing UTC-hour window must lie within one day. Existing policy is
never silently overwritten. Fleet pins and windows use the same policy file
and common engine. Staging and checks do not interrupt running work.

The stable launcher and process-custody helper live under `InstallationRoot\bin`,
outside `current.json`. An interrupted attempt uses its retained predecessor's
runtime for reconciliation. An active candidate is verified through its retained
predecessor before depending on the candidate executable. Explicit
`-Operation reconcile -RetryReceipt ORIGINAL_FAILURE_ID` forwards the original
receipt override to that predecessor. Never delete a retained predecessor
while recovery depends on it.

Other operations mirror the common lifecycle CLI:

```powershell
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake `
  -Operation stage -Version EXACT_TAG -Directory C:\Private\SignedRelease
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake `
  -Operation apply -Version EXACT_TAG -Manual
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake -Operation verify
C:\Wake\bin\run_windows_lifecycle.ps1 -InstallationRoot C:\Wake `
  -Operation rollback -Version PREVIOUS_TAG
```

The Windows adapter checks both packages' schema/protocol/rollback contracts
and runs the candidate's non-mutating configuration validator. The common
engine closes admission and drains messages before requesting quiescence.
Additional managed descendants hold activation. Native task stop must remove
its worker tree; an orphan is an error. Local verification checks the selected
runtime, task invocation, PostgreSQL and journal integrity. Peer verification
uses worker-emitted health tied to that invocation, avoiding a competing owner.
An unreachable peer remains pending. Full integrated package publication and
physical Windows reboot qualification belong to cross-platform acceptance.
