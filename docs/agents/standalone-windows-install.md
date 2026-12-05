# Standalone Windows spoke

Run `scripts/wake_windows_lifecycle.ps1` with Windows PowerShell 5.1 or newer.
Keep `windows_process_job.ps1` beside the bootstrap; registration copies it
next to the installed launcher.
No Fleet, Python setup or Rust toolchain is required. Use the independently
trusted release public key and OpenSSL with Ed25519 support (Git for Windows
provides a compatible OpenSSL). Supply `-OpenSSLPath` when needed. Windows
x86_64 and native `tar.exe` are required.

The published `v0.22.0.dev44` Windows Wake package has a startup defect in the
spoke command's exception import. Do not deploy that package as a spoke.
The corrected candidate requires a new signed release before production use;
local candidate verification does not change the immutable published release.

```powershell
$tool = '.\scripts\wake_windows_lifecycle.ps1'
$version = 'EXACT_QUALIFIED_TAG'
& $tool -Operation install -Version $version -Fetch `
  -ReleaseDirectory C:\Temp\wake-release -TrustedPublicKey C:\Private\wake.pub.pem
& $tool -Operation configure -Version $version `
  -Config C:\Private\spoke.json -StableTimeConfig C:\Private\clock-client.json
& $tool -Operation check -Version $version
& $tool -Operation start -Version $version
& $tool -Operation verify -Version $version
```

`verify-release` checks a set without installing. Omit `-Fetch` for an offline
signed set. The installer validates the signature, exact version and both
Windows archives, pins the public key under the installation root, and stages
the complete pair under `releases\TAG`. It preserves an existing installation
and refuses replacing an already staged release. A changed signing key requires
a trusted transition, never a fresh silent trust choice.

The default root is `%LOCALAPPDATA%\codex-wake`; use `-InstallationRoot` for an
independent installation. Credentials, journals and configuration stay outside
release directories. `current.json` contains `version` and the absolute
`release` path. The stable task launcher reads that file on each start, which
allows a future updater to select a release without Windows symlink privileges.

Spoke JSON uses `root`, `bindings`, `origin`, `peer_id`, `credential_file`,
`owner_dsn_file`, `directory`, and optional `ca_file`. All file references must
be absolute and existing. Keep the journal and credentials private to the
service identity. Provision its PostgreSQL database and enroll the peer at the
hub first. The native Windows clock client currently requires a functioning
StableTime service; the clock-client JSON references its loopback HTTPS URL,
token file and CA file. Configure by reference; the installer does not rotate
or copy service credentials. `check` requires a real PostgreSQL query and
qualified time. Add `-RequireTailscale` for deployments whose transport uses it.

Task registration requires an elevated PowerShell session for the service
account on hosts that restrict Task Scheduler CIM access. Registration creates
one startup task named `CodexWake-Spoke` by default (`-TaskName` overrides it),
with a limited S4U principal, restart-on-failure, unlimited run duration and no
overlapping instances. A launcher-owned Windows Job Object terminates only
its assigned worker process tree when the task stops, so restarts do not
leave an orphaned worker. S4U does not carry Windows network credentials; use
explicit application credentials for PostgreSQL and the hub. If the host needs
password logon, pass `-ServiceCredential` privately as a PSCredential for the
same account. Changing service identities is a separate operation. The script
refuses taking over an existing task or configuration.

`verify` checks the native task and exact packaged Python executable, selected
release, process arguments/configuration and runtime hash. It reads the worker's emitted health from a log bound to the current launcher
PID and selected release, and fails when connected role health is not ready.
It avoids launching a competing owner against the running worker's journal. Startup without
interactive login requires the task's startup trigger and the host's batch
logon policy. Qualify an actual Windows reboot on a disposable system before
claiming reboot acceptance; restarting a task proves only task recovery.

A Windows operator can configure an already staged remote Linux hub over its
existing SSH identity:

```powershell
& $tool -Operation remote-config -Version $version -Config C:\Private\hub.json `
  -RemoteHost user@linux-host -RemoteScriptsPath /opt/wake-bootstrap/scripts `
  -RemoteConfigPath /home/user/private/hub-install.json
```

This transfers JSON with native SCP into an existing mode-700 directory
owned by the SSH user, creates a new mode-600 remote source file, then runs the same Linux `configure_linux_release.sh` and
`check_linux_release.sh` commands used locally. The remote scripts and pinned
release must already be present. Existing SSH trust and noninteractive
credentials are required. Optional `-RemotePort`, `-SSHIdentityFile` and
`-SSHKnownHostsFile` select an existing SSH route and trust file. This operation configures and enables the hub;
starting it and checking application health are explicit Linux operations.
