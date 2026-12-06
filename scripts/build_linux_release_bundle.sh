#!/usr/bin/env bash
# Assemble a Wake package on Linux from a pinned Python archive and offline wheels.
set -euo pipefail

if [[ $# != 5 ]]; then
    echo "Usage: $0 PYTHON_ARCHIVE PYTHON_SHA256 WHEELHOUSE WAKE_VERSION OUTPUT.tar.gz" >&2
    exit 2
fi

source_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
runtime=$(realpath -- "$1")
runtime_sha=$2
wheelhouse=$(realpath -- "$3")
version=$4
output=$(realpath -m -- "$5")

if [[ ! $runtime_sha =~ ^[a-f0-9]{64}$ || ! $version =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo "Expected an exact SHA-256 digest and Wake package version." >&2
    exit 2
fi
if [[ -e $output || -L $output ]]; then
    echo "Output already exists: $output" >&2
    exit 2
fi

printf '%s  %s\n' "$runtime_sha" "$runtime" | sha256sum --check --status
staging=$(mktemp -d -- "$(dirname -- "$output")/.wake-bundle.XXXXXX")
trap 'rm -rf -- "$staging"' EXIT
bundle="$staging/bundle"
mkdir -- "$bundle"
tar --extract --gzip --file "$runtime" --directory "$bundle" --no-same-owner

python="$bundle/python/bin/python3"
"$python" -I -m pip --isolated install --disable-pip-version-check --no-index \
    --only-binary=:all: --find-links "$wheelhouse" "codex-wake[mcp,postgres,release]==$version"
"$python" -I -m pip --isolated check

mkdir -p -- "$bundle/bin" "$bundle/share/systemd/user"
install -m 644 -- "$source_root"/packaging/linux/*.service "$bundle/share/systemd/user/"
install -m 644 -- "$source_root"/packaging/linux/*.timer "$bundle/share/systemd/user/"
install -m 644 -- "$source_root/packaging/wake-lifecycle.json" "$bundle/share/wake-lifecycle.json"
mkdir -- "$bundle/share/lifecycle"
for script in verify_linux_release_set install_linux_release_set configure_linux_release check_linux_release verify_linux_service configure_linux_lifecycle run_linux_lifecycle install_wsl_release start_wsl_release; do
    install -m 755 -- "$source_root/scripts/$script.sh" "$bundle/share/lifecycle/"
done
for entry in codex-wake:entrypoint codex-waked:daemon codex-wake-mcp:mcp_server; do
    name=${entry%:*}
    module=${entry#*:}
    cat > "$bundle/bin/$name" <<LAUNCHER
#!/bin/sh
set -eu
root=\$(CDPATH= cd -- "\$(dirname -- "\$0")/.." && pwd)
exec "\$root/python/bin/python3" -I -B -m codex_wake.$module "\$@"
LAUNCHER
    chmod 755 "$bundle/bin/$name"
done
"$bundle/bin/codex-wake" release-set --help >/dev/null

tar --create --gzip --file "$staging/result.tar.gz" --directory "$bundle" .
ln -- "$staging/result.tar.gz" "$output"
sha256sum -- "$output"
