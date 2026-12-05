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

## Inspect and recover

Use `codex-wake restore --json` to inspect saved views, `codex-wake restore --preview 3` to check placement, and `codex-wake restore 3` to recover a selected tab. In the JSON roster, `panes[].direct_ssh` records the observed connection, destination tty, exact conversation, account scope, verification time and time basis. An ordinary unregistered SSH pane carries its alias, explicit login when available, and the reason verification was unavailable.

The source joins the TCP connection owned by the foreground SSH process to the destination SSH terminal and native client. A directly resumed client supplies an explicit thread ID. A client without one requires a unique destination-native conversation name and directory matching its source terminal title. Multiplexed OpenSSH transports, proxy hops or address translation can prevent a unique end-to-end connection match. Ambiguous and inaccessible bindings remain held.

The monitor shares one observation and backoff schedule per destination scope. When a destination is unavailable, the last verified binding retains its time and becomes stale. Manual restore rechecks both ends, preserves unrelated panes, and records uncertain launch outcomes before another attempt can create a duplicate.
