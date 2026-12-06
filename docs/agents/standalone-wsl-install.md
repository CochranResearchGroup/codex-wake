# Standalone WSL spoke

A WSL spoke is an independent Linux installation. Its release prefix is
`~/.local/share/codex-wake`, configuration is `~/.config/codex-wake`, and its
updater settings are `~/.config/codex-wake/lifecycle.json` inside the selected
WSL distribution and Linux user's home. Native Windows installation settings,
release selection and updater state remain separate. Do not share a prefix or
configuration directory between installations.

Follow `standalone-linux-install.md` for the signed release trust, PostgreSQL,
configuration and role-health requirements. Enable systemd in the selected
WSL distribution's `/etc/wsl.conf` and enable lingering for its service owner.
Both are explicit administrator prerequisites. Distribution restart is needed
when enabling systemd; do not shut down other distributions.

As the non-root service owner inside the selected distribution:

```sh
scripts/install_wsl_release.sh --fetch /tmp/wake-release PUBLIC_KEY v0.22.0.dev44
scripts/configure_linux_release.sh v0.22.0.dev44 spoke /absolute/private/spoke.json
scripts/check_linux_release.sh v0.22.0.dev44 spoke
~/.local/lib/codex-wake/start_wsl_release.sh probe
```

Use a distinct enrolled peer ID, journal root and owner database. Keep private
credentials in this installation's configuration area. The WSL wrapper uses
the same pinned Linux package and verification as a generic Linux install.
It also installs a stable startup entrypoint outside versioned release trees.
The current release symlink remains the Linux updater's authority.

Windows starts before WSL. As the Windows account that owns the distribution,
open an elevated PowerShell and register its boot task. Keep
`register_wsl_release_startup.ps1`, `run_wsl_release.ps1` and
`windows_process_job.ps1` together:

```powershell
.\register_wsl_release_startup.ps1 -Distribution wsl-test -LinuxUser wake -LinuxEntrypoint /home/wake/.local/lib/codex-wake/start_wsl_release.sh
```

Registration probes the actual distribution/user installation before writing
an AtStartup task. It refuses existing task/configuration ownership. The task
uses that Windows owner's S4U logon by default. An optional `PSCredential`
selects password-backed task logon without an interactive login. Windows
Task Scheduler stores that credential through its native API; Wake does not
write it into configuration, command arguments or receipts. The credential
must identify the same Windows distribution owner.
When password-backed logon is selected, obtain the credential through
`Get-Credential -UserName "$env:USERDOMAIN\$env:USERNAME"` and pass that
object with `-Credential`; never put its password on the command line.
Registration reports `startup_verified: false` until the registered task's
actual service and connected-health checks pass. The optional password path
also requires its own startup verification. Startup entrypoints must be
absolute Linux paths without spaces or shell metacharacters. This avoids a
qualified WSL native argument-parsing failure where quoted distribution
tokens were treated as an unknown distribution. The task explicitly invokes
`wsl.exe --distribution ... --user ...`, and starts
the already enabled Linux spoke service. Its foreground lifetime process
keeps WSL running; its Windows runner retries an ended WSL invocation while
retaining task custody. Task Scheduler also retries a failed runner. It does not start a
terminal or tab manager and does not select native Windows Wake services.
The runner owns its Windows child process through a kill-on-close Job Object.
Stopping that task ends its own WSL invocation without terminating the
distribution or unrelated clients.

Start the registered task with `Start-ScheduledTask` for an initial check.
Inspect its state and `Get-ScheduledTaskInfo`, then run the Linux installed
identity verifier and spoke `tick` check described in the Linux guide. A
running Windows task alone does not prove connected spoke health.
Its `startup-status.json` identifies the runner and child PID or retry state;
adjacent stdout/stderr logs preserve WSL startup errors. These files contain
operational diagnostics, not the supplied task password.
`startup-context.json` records the task's Windows SID/profile and visible
distribution names so logon/profile failures can be distinguished from a
missing WSL installation. Keep these user-scoped diagnostics private.

Qualify Windows boot recovery on a disposable Windows host: shut down the
selected disposable distribution, reboot that host, and collect task,
new Linux service PID, exact release/runtime identity and connected-health
evidence before an interactive login. A distribution restart or manually
started scheduled task is useful qualification but is not Windows reboot
acceptance. Never reboot the working host for this check.

Remove only this registration with the same registration parameters plus
`-Unregister`. This removes its scheduled task; it preserves configuration,
Linux durable state and release files for inspection or re-registration.
