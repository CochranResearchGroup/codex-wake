# Direct SSH terminal restore

On Linux or WSL, a source tmux monitor can discover a foreground OpenSSH client on a registered destination. Configure each destination execution scope once. Ordinary SSH sessions and Codex conversations require no individual setup.

## Register a destination

Use the existing HostRegistry entry for the destination. The route must identify the exact registered host, environment, authority and generation. SSH must authenticate with the intended login account using the registered destination and strict host key verification.

On the destination, place a mode-0600 JSON file owned by the login account at a canonical private path. For example, the following profile represents one account and native app-server. Replace sample values with the actual registered target and destination paths.

```json
{
  "owner": {
    "host": "workstation",
    "environment": "linux",
    "authority": "workstation-owner",
    "generation": "example-generation"
  },
  "hostname": "workstation",
  "account": "alice",
  "harness": {
    "codex": "/opt/codex/bin/codex",
    "codex_home": "/home/alice/.codex",
    "endpoint": "unix:///home/alice/.codex/app-server-control/app-server-control.sock"
  },
  "allow_saved_resume": true
}
```

Setting `allow_saved_resume` to `false` permits reconnection to a loaded exact thread and holds a request to load a saved one. The destination checks its hostname, Unix account, native home and build generation, endpoint, namespace, thread ID and directory.

On the source, create a mode-0600 file in the existing Wake root at `direct-ssh/routes/<ssh-alias>.json`. To distinguish explicit logins for the same alias, use `direct-ssh/routes/<user>@<ssh-alias>.json`. The source route uses the same owner object as the destination.

```json
{
  "owner": {
    "host": "workstation",
    "environment": "linux",
    "authority": "workstation-owner",
    "generation": "example-generation"
  },
  "account": "alice",
  "registry": "/home/alice/.local/state/codex-wake/controller/hosts.sqlite",
  "receiver_argv": [
    "/opt/wake/bin/codex-wake", "ssh-views", "destination", "--config",
    "/home/alice/.config/codex-wake/direct-ssh.json"
  ]
}
```

Set `ssh_config` to a canonical private OpenSSH configuration file when needed. The registered transport can also name this exact receiver directly, in which case omit `receiver_argv`. Source observation never replays a saved command line. Local placement and remote execution retain separate ownership.

The inventory distinguishes two idle remote login shells by their SSH connection
and destination TTY. Shell-only rows retain this evidence and report a held
restore because they have no verified conversation to resume. For a foreground
Codex client launched without a thread ID, Wake refreshes native thread names
across the destination before matching its terminal title and working directory.
A duplicate name in that directory leaves the conversation unverified.

## Inspect and recover

Use `codex-wake restore --json` to inspect saved views, `codex-wake restore --preview 3` to check placement, and `codex-wake restore 3` to recover a selected tab. In the JSON roster, `panes[].direct_ssh` records the observed connection, destination tty, exact conversation, account scope, verification time and time basis. An ordinary unregistered SSH pane carries its alias, explicit login when available, and the reason verification was unavailable.

The source joins the TCP connection owned by the foreground SSH process to the destination SSH terminal and native client. A directly resumed client supplies an explicit thread ID. A client without one requires a unique destination-native conversation name and directory matching its source terminal title. Multiplexed OpenSSH transports, proxy hops or address translation can prevent a unique end-to-end connection match. Ambiguous and inaccessible bindings remain held.

The monitor shares one observation and backoff schedule per destination scope. When a destination is unavailable, the last verified binding retains its time and becomes stale. Manual restore rechecks both ends, preserves unrelated panes, and records uncertain launch outcomes before another attempt can create a duplicate.

## Recover a window inside a managed remote tmux session

On a Linux or WSL destination, add the following field to the private destination profile. Use the real tmux socket and the canonical managed session name. The socket must be in a private directory owned by the destination login.

```json
"managed_tmux": {
  "socket": "/home/alice/.local/state/terminal/tmux.sock",
  "session": "work"
}
```

A tmux-only destination can omit the native `harness` field. Its saved layouts can be reconnected and explicitly rebuilt. A configured harness also enables exact conversation recovery over direct SSH.

Each foreground SSH client is joined to the actual destination client PID, tty, session generation and window ID. Ordinary tmux clients and grouped Byobu clients work. The roster stores each distinct layout once. Inspect `nested_layouts` in `codex-wake restore --json` for the windows, saved numbers, pane directories, split layout and verified native threads. Each source pane's `direct_ssh.nested` identifies its saved window and refers to that shared layout.

The monitor retains each changed layout in the source Wake root and independently confirms it at the destination. If the SSH host uses a forced-command allowlist, permit the installed destination receiver's `retain-layouts` verb alongside `inventory`, `check` and `present`. Inspection and preview leave the destination's saved layout records untouched.

Use `codex-wake restore --preview 3` and `codex-wake restore 3` as usual. A manually reconnected window is reused at its verified current location. A missing presentation joins the existing remote session through a tmux control-mode client. It renders the saved window, sends typed input to that window's active pane and leaves other clients' window selection and terminal size intact. Press **Ctrl-]** to detach this window view. Use an ordinary tmux client for tmux command mode, selecting a different pane or navigating to a different window.

If the managed session is gone, ordinary restore and `--all` use direct SSH for a verified saved native conversation. A view without a verified direct conversation is held. To recreate the saved nesting, select it explicitly.

```sh
codex-wake restore --preview --rebuild-nested 3
codex-wake restore --rebuild-nested 3
```

This rebuilds the entire saved remote session required by tab 3, then presents that tab's window. Use `--all --rebuild-nested` to select every eligible local view. Rebuild requires the destination's retained layout, the same registered account and execution scope, and an absent canonical session. A same-name session with a different generation is held. Each verified native conversation goes through destination-owned exact resume. Other panes start a fresh shell in the saved directory. Restore preserves the saved window numbers, split geometry and active panes. A completed rebuild records its new window IDs so repeated restore can find each one.

Windows psmux supports separate host-approved management operations. Its bridge reports pane process images and creation times. The bridge currently exposes neither a Windows OpenSSH connection-to-terminal join nor a window-pinned tmux control-mode stream. Automatic nested SSH recovery therefore requires a Linux or WSL tmux source and destination. WSL processes that call Windows `ssh.exe` also lack the Linux foreground-SSH evidence required here.
