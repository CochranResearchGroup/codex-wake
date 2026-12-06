#!/usr/bin/env bash
# Check the configured role's external prerequisites with the staged runtime.
set -euo pipefail
require_tailscale=no
if [[ ${1:-} == --require-tailscale ]]; then
    require_tailscale=yes
    shift
fi
if [[ $# != 2 || ! $2 =~ ^(hub|spoke)$ || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo "Usage: $0 [--require-tailscale] EXACT_TAG hub|spoke" >&2
    exit 2
fi
release="$HOME/.local/share/codex-wake/releases/$1"
config="$HOME/.config/codex-wake/$2.json"
"$release/python/bin/python3" -I -B - "$config" "$2" "$release" "$require_tailscale" <<'PY'
import json
from pathlib import Path
import shutil
import subprocess
import sys
import psycopg

config_file, role, release, require_tailscale = sys.argv[1:]
config = json.loads(Path(config_file).read_text())
dsn_file = config['wake_network']['dsn_file'] if role == 'hub' else config['owner_dsn_file']
dsn = Path(dsn_file).read_text().strip()
with psycopg.connect(dsn, connect_timeout=10) as connection:
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
        if cursor.fetchone() != (1,):
            raise RuntimeError('PostgreSQL check failed')
tailscale_state = 'not_required'
if require_tailscale == 'yes':
    if shutil.which('tailscale') is None:
        raise SystemExit('Required prerequisite unavailable: tailscale')
    tailscale = subprocess.run(['tailscale', 'status', '--json'], check=True, capture_output=True, text=True, timeout=15)
    state = json.loads(tailscale.stdout)
    if state.get('BackendState') != 'Running':
        raise RuntimeError('Tailscale is not running')
    tailscale_state = 'running'
print(json.dumps({'status': 'ready', 'role': role, 'release': release,
                  'postgres': 'connected', 'tailscale': tailscale_state}))
PY
