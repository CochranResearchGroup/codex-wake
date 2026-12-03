#!/usr/bin/env bash
# Verify an offline Linux release set before using its bundled runtime.
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: $0 RELEASE_DIRECTORY TRUSTED_PUBLIC_KEY EXACT_TAG" >&2
    exit 2
fi

root=$(realpath -- "$1")
key=$2
version=$3
case $(uname -m) in
    x86_64) target=linux-x86_64 ;;
    aarch64) target=linux-aarch64 ;;
    *) echo 'Unsupported Linux architecture.' >&2; exit 2 ;;
esac

for command in openssl jq sha256sum; do
    if ! command -v "$command" >/dev/null; then
        echo "Required bootstrap command unavailable: $command" >&2
        exit 2
    fi
done
for path in "$root/wake-release.json" "$root/wake-release.sig" "$key"; do
    [[ -f $path && ! -L $path ]] || { echo "Expected a regular file: $path" >&2; exit 2; }
done
[[ $(stat -c '%s' "$root/wake-release.json") -le 65536 ]]
[[ $(stat -c '%s' "$root/wake-release.sig") -eq 64 ]]
[[ $(stat -c '%s' "$key") -le 4096 ]]
openssl pkeyutl -verify -rawin -pubin -inkey "$key" \
    -sigfile "$root/wake-release.sig" -in "$root/wake-release.json" >/dev/null

records=$(jq -er --arg target "$target" --arg version "$version" '
    select(.schema_version == 1 and .version == $version)
    | [.artifacts[] | select(.target == $target)]
    | select(map(.component) | sort == ["codex-modded", "wake"])
    | select(.[0].name != .[1].name)
    | .[]
    | select(
        (.name | test("^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"))
        and (.sha256 | test("^[a-f0-9]{64}$"))
        and (.size | type == "number" and . > 0 and . == floor)
    )
    | [.name, .size, .sha256] | @tsv
' "$root/wake-release.json")
[[ $(wc -l <<< "$records") -eq 2 ]] || { echo 'Expected two release packages.' >&2; exit 2; }

while IFS=$'\t' read -r name size digest; do
    # Enforce a shell-side length and character check before resolving the path.
    [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ && $size =~ ^[0-9]+$ ]]
    path="$root/$name"
    [[ -f $path && ! -L $path && $(stat -c '%s' "$path") == "$size" ]] ||
        { echo "Invalid release artifact: $name" >&2; exit 2; }
    actual=$(sha256sum < "$path")
    [[ ${actual%% *} == "$digest" ]] ||
        { echo "Release digest mismatch: $name" >&2; exit 2; }
done <<< "$records"

jq -cn --arg version "$version" --arg target "$target" \
    '{status:"verified", version:$version, target:$target}'
