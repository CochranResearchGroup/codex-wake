#!/usr/bin/env bash
# Windows startup task's foreground lifetime and verification entrypoint.
set -euo pipefail
if [[ $# != 1 || ! $1 =~ ^(probe|run)$ ]]; then
    echo "Usage: $0 probe|run" >&2
    exit 2
fi
[[ $(uname -r) == *[Mm]icrosoft* ]] || { echo 'This entrypoint requires WSL.' >&2; exit 2; }
[[ $(ps -p 1 -o comm=) == systemd ]] || { echo 'Enable systemd in /etc/wsl.conf and restart this distribution.' >&2; exit 2; }
uid=$(id -u)
[[ $uid != 0 ]] || { echo 'Use the configured non-root Wake service owner.' >&2; exit 2; }
prefix="$HOME/.local/share/codex-wake"
release=$(readlink -f -- "$prefix/current")
[[ -x "$release/bin/codex-wake" && -f "$HOME/.config/codex-wake/spoke.json" ]]
[[ -e /var/lib/systemd/linger/$(id -un) ]] || { echo 'Enable lingering for the Wake service owner.' >&2; exit 2; }
export XDG_RUNTIME_DIR="/run/user/$uid"
for ((attempt=0; attempt<30; attempt++)); do
    if [[ -S "$XDG_RUNTIME_DIR/bus" ]]; then break; fi
    sleep 1
done
systemctl --user is-enabled --quiet codex-wake-spoke.service
if [[ $1 == probe ]]; then
    jq -cn --arg distribution "${WSL_DISTRO_NAME:?Missing WSL distribution identity}" \
      --arg user "$(id -un)" --argjson uid "$uid" --arg machine_id "$(cat /etc/machine-id)" \
      --arg release "$release" --arg prefix "$prefix" \
      '{status:"configured",platform:"wsl",distribution:$distribution,user:$user,uid:$uid,machine_id:$machine_id,release:$release,installation_root:$prefix}'
    exit
fi
systemctl --user start codex-wake-spoke.service
systemctl --user is-active --quiet codex-wake-spoke.service
# WSL does not treat systemd services as a distribution lifetime request.
# Keep this native invocation alive; Task Scheduler restarts it on failure.
while systemctl --user is-active --quiet codex-wake-spoke.service; do
    sleep 10
done
echo 'Wake spoke stopped; Windows startup task must retry.' >&2
exit 1
