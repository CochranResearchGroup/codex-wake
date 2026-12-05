#!/usr/bin/env bash
# Check the configured role's external prerequisites with the staged runtime.
set -euo pipefail
if [[ $# != 2 || ! $2 =~ ^(hub|spoke)$ || ! $1 =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo "Usage: $0 EXACT_TAG hub|spoke" >&2
    exit 2
fi
release="$HOME/.local/share/codex-wake/releases/$1"
config="$HOME/.config/codex-wake/$2.json"
"$release/python/bin/python3" -I - "$config" "$2" "$release" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
import psycopg

config_file, role, release = sys.argv[1:]
config = json.loads(Path(config_file).read_text())
dsn_file = config['wake_network']['dsn_file'] if role == 'hub' else config['owner_dsn_file']
dsn = Path(dsn_file).read_text().strip()
with psycopg.connect(dsn, connect_timeout=10) as connection:
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
        if cursor.fetchone() != (1,):
            raise RuntimeError('PostgreSQL check failed')
tailscale = subprocess.run(['tailscale', 'status', '--json'], check=True, capture_output=True, text=True, timeout=15)
state = json.loads(tailscale.stdout)
if state.get('BackendState') != 'Running':
    raise RuntimeError('Tailscale is not running')
print(json.dumps({'status': 'ready', 'role': role, 'release': release,
                  'postgres': 'connected', 'tailscale': 'running'}))
PY
