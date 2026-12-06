#!/usr/bin/env bash
# Verify systemd is running the selected role from the selected release.
set -euo pipefail
if [[ $# != 2 || ! $2 =~ ^(hub|spoke)$ || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo "Usage: $0 EXACT_TAG hub|spoke" >&2
    exit 2
fi
version=$1
role=$2
release=$(realpath -- "$HOME/.local/share/codex-wake/releases/$version")
[[ $(readlink -f "$HOME/.local/share/codex-wake/current") == "$release" ]]
unit="codex-wake-$role.service"
systemctl --user is-active --quiet "$unit"
pid=$(systemctl --user show "$unit" --property=MainPID --value)
[[ $pid =~ ^[1-9][0-9]*$ ]]
"$release/python/bin/python3" -I -B - "$pid" "$release" "$role" "$unit" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

pid, release, role, unit = sys.argv[1:]
root = Path(release)
process = Path('/proc') / pid
expected = root / 'python/bin/python3'
if (process / 'exe').resolve() != expected.resolve():
    raise RuntimeError('service executable differs from selected runtime')
arguments = (process / 'cmdline').read_bytes().split(b'\0')
required = b'connectors' if role == 'hub' else b'wake-network-spoke'
if b'codex_wake.entrypoint' not in arguments or required not in arguments:
    raise RuntimeError('service command differs from selected role')
with expected.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
print(json.dumps({'status': 'running', 'unit': unit, 'pid': int(pid),
                  'release': release, 'runtime_sha256': digest, 'role': role}))
PY
