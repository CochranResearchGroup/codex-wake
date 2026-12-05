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
`register_wsl_release_startup.ps1` and `run_wsl_release.ps1` together:

```powershell
.\register_wsl_release_startup.ps1 -Distribution wsl-test -LinuxUser wake -LinuxEntrypoint /home/wake/.local/lib/codex-wake/start_wsl_release.sh
```

Registration probes the actual distribution/user installation before writing
an AtStartup task. It refuses existing task/configuration ownership. The task
uses that Windows owner's S4U identity, needs no saved password or interactive
login, explicitly invokes `wsl.exe --distribution ... --user ...`, and starts
the already enabled Linux spoke service. Its foreground lifetime process
keeps WSL running; Windows retries a failed invocation. It does not start a
terminal or tab manager and does not select native Windows Wake services.

Start the registered task with `Start-ScheduledTask` for an initial check.
Inspect its state and `Get-ScheduledTaskInfo`, then run the Linux installed
identity verifier and spoke `tick` check described in the Linux guide. A
running Windows task alone does not prove connected spoke health.

Qualify Windows boot recovery on a disposable Windows host: shut down the
selected disposable distribution, reboot that host, and collect task,
new Linux service PID, exact release/runtime identity and connected-health
evidence before an interactive login. A distribution restart or manually
started scheduled task is useful qualification but is not Windows reboot
acceptance. Never reboot the working host for this check.

Remove only this registration with the same registration parameters plus
`-Unregister`. This removes its scheduled task; it preserves configuration,
Linux durable state and release files for inspection or re-registration.
