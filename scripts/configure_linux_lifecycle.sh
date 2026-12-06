#!/usr/bin/env bash
# Enable startup/daily release checks; application stays opt-in.
set -euo pipefail
umask 077
if [[ $# -lt 2 || $# -gt 3 || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ || ! $2 =~ ^(hub|spoke|hub,spoke)$ ]]; then
    echo "Usage: $0 EXACT_TAG hub|spoke|hub,spoke [stable|prerelease]" >&2
    exit 2
fi
channel=${3:-stable}
[[ $channel == stable || $channel == prerelease ]]
prefix="$HOME/.local/share/codex-wake"
release="$prefix/releases/$1"
[[ $(readlink -f "$prefix/current") == "$release" ]]
[[ -f "$prefix/trust/release.pem" ]]
"$release/python/bin/python3" -I -B -c 'import codex_wake.release_lifecycle'
config="$HOME/.config/codex-wake/lifecycle.json"
[[ ! -e $config ]] || { echo 'Lifecycle policy already exists; preserve and edit it explicitly.' >&2; exit 2; }
mkdir -p -- "$(dirname -- "$config")" "$HOME/.config/systemd/user"
mkdir -p -- "$prefix/bin"
install -m 700 -- "$release/share/lifecycle/run_linux_lifecycle.sh" "$prefix/bin/codex-wake-lifecycle"
jq -cn --arg prefix "$prefix" --arg key "$prefix/trust/release.pem" --arg channel "$channel" --arg roles "$2" \
    '{prefix:$prefix,target:"linux-x86_64",trusted_key:$key,channel:$channel,checks_enabled:true,automatic_apply:false,service_manager:"systemd-user",roles:($roles|split(","))}' > "$config"
for unit in codex-wake-update.service codex-wake-update-startup.service codex-wake-update.timer; do
    install -m 600 -- "$release/share/systemd/user/$unit" "$HOME/.config/systemd/user/$unit"
done
systemctl --user daemon-reload
systemctl --user enable codex-wake-update-startup.service
systemctl --user enable --now codex-wake-update.timer
jq -cn --arg config "$config" '{status:"configured",configuration:$config,checks_enabled:true,automatic_apply:false}'
