#!/usr/bin/env bash
# Install the Linux package into this WSL distribution's independent owner home.
set -euo pipefail
[[ $(uname -r) == *[Mm]icrosoft* ]] || { echo 'This installer requires WSL.' >&2; exit 2; }
[[ $(id -u) != 0 ]] || { echo 'Install as the non-root Wake service owner.' >&2; exit 2; }
script_dir=$(dirname -- "$(realpath -- "$0")")
"$script_dir/install_linux_release_set.sh" "$@"
entrypoints="$HOME/.local/lib/codex-wake"
mkdir -p -- "$entrypoints"
install -m 755 -- "$script_dir/start_wsl_release.sh" "$entrypoints/start_wsl_release.sh"
jq -cn --arg distribution "${WSL_DISTRO_NAME:?Missing WSL distribution identity}" \
  --arg user "$(id -un)" --arg root "$HOME/.local/share/codex-wake" \
  --arg entrypoint "$entrypoints/start_wsl_release.sh" \
  '{status:"installed",platform:"wsl",distribution:$distribution,user:$user,installation_root:$root,startup_entrypoint:$entrypoint}'
