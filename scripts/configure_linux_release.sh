#!/usr/bin/env bash
# Register a staged release and private role configuration for the current user.
set -euo pipefail
umask 077
if [[ $# != 3 || ! $2 =~ ^(hub|spoke)$ || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo "Usage: $0 EXACT_TAG hub|spoke ROLE_CONFIG" >&2
    exit 2
fi
version=$1
role=$2
config=$(realpath -- "$3")
prefix="$HOME/.local/share/codex-wake"
release="$prefix/releases/$version"
unit="codex-wake-$role.service"
[[ -f $config && ! -L $config ]]
[[ -x "$release/bin/codex-wake" && -f "$release/share/systemd/user/$unit" ]]
configuration="$HOME/.config/codex-wake"
units="$HOME/.config/systemd/user"
mkdir -p -- "$configuration" "$units"
if [[ -e "$configuration/$role.json" ]]; then
    echo "Role already configured: $role" >&2
    exit 2
fi
if [[ -e "$prefix/current" || -L "$prefix/current" ]]; then
    [[ $(readlink -f "$prefix/current") == "$release" ]] || {
        echo 'Select an upgrade through the updater before registering this role.' >&2
        exit 2
    }
fi
"$release/python/bin/python3" -I -B - "$role" "$config" <<'PYTHON'
import json
from pathlib import Path
import sys

role, filename = sys.argv[1:]
if role == 'hub':
    from codex_wake.external_connector import load_config
    load_config(filename)
else:
    value = json.loads(Path(filename).read_text())
    required = {'root', 'bindings', 'origin', 'peer_id', 'credential_file', 'owner_dsn_file', 'directory'}
    if not isinstance(value, dict) or not required <= value.keys() <= required | {'ca_file'}:
        raise ValueError('spoke configuration lacks required fields')
    from codex_wake.message_owner import _private
    from codex_wake.wake_network_spoke import PeerHTTPS
    _private(filename)
    _private(value['root'], directory=True)
    if not isinstance(value['bindings'], dict):
        raise ValueError('spoke bindings must be an object')
    PeerHTTPS(value['origin'], value['peer_id'], value['credential_file'], ca_file=value.get('ca_file'))
    for name in ('credential_file', 'owner_dsn_file', 'directory'):
        if not Path(value[name]).is_absolute() or not Path(value[name]).is_file():
            raise ValueError('spoke configuration requires existing absolute file references')
PYTHON
install -m 600 -- "$config" "$configuration/$role.json"
install -m 600 -- "$release/share/systemd/user/$unit" "$units/$unit"
if [[ ! -L "$prefix/current" ]]; then
    ln -s -- "$release" "$prefix/current"
fi
systemctl --user daemon-reload
systemctl --user enable "$unit"
jq -cn --arg role "$role" --arg release "$release" --arg unit "$unit" \
    '{status:"configured",role:$role,release:$release,unit:$unit}'
