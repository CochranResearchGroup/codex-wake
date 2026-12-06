#!/usr/bin/env bash
# Fetch or verify a Linux release set before using its bundled runtime.
set -euo pipefail

fetch=no
if [[ ${1:-} == --fetch ]]; then
    fetch=yes
    shift
fi
if [[ $# != 3 ]]; then
    echo "Usage: $0 [--fetch] RELEASE_DIRECTORY TRUSTED_PUBLIC_KEY EXACT_TAG" >&2
    exit 2
fi

key=$2
version=$3
if [[ ! $version =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]; then
    echo 'Expected an exact release tag.' >&2
    exit 2
fi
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
if [[ $fetch == yes ]]; then
    command -v curl >/dev/null || { echo 'Required bootstrap command unavailable: curl' >&2; exit 2; }
    destination=$(realpath -ms -- "$1")
    if [[ -e $destination || -L $destination ]]; then
        echo "Release destination already exists: $destination" >&2
        exit 2
    fi
    root=$(mktemp -d -- "$(dirname -- "$destination")/.wake-fetch.XXXXXX")
    trap 'rm -rf -- "$root"' EXIT
    base="https://github.com/CochranResearchGroup/codex-wake/releases/download/$version"
    download() {
        local name=$1 maximum=$2
        curl --disable --fail --silent --show-error --location --proto '=https' \
            --proto-redir '=https' --connect-timeout 15 --max-time 300 \
            --max-filesize "$maximum" --output "$root/$name" "$base/$name"
    }
    download wake-release.json 65536
    download wake-release.sig 64
else
    root=$(realpath -- "$1")
fi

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
    | select((.[0].name | ascii_downcase) != (.[1].name | ascii_downcase))
    | .[]
    | select(
        (.name | test("^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"))
        and (.name | ascii_downcase | . != "wake-release.json" and . != "wake-release.sig")
        and (.sha256 | test("^[a-f0-9]{64}$"))
        and (.size | type == "number" and . > 0 and . == floor)
    )
    | [.name, .size, .sha256] | @tsv
' "$root/wake-release.json")
[[ $(wc -l <<< "$records") -eq 2 ]] || { echo 'Expected two release packages.' >&2; exit 2; }

while IFS=$'\t' read -r name size digest; do
    # Enforce a shell-side length and character check before resolving the path.
    [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ && $size =~ ^[0-9]+$ ]]
    if [[ $fetch == yes ]]; then
        download "$name" "$size"
    fi
    path="$root/$name"
    [[ -f $path && ! -L $path && $(stat -c '%s' "$path") == "$size" ]] ||
        { echo "Invalid release artifact: $name" >&2; exit 2; }
    actual=$(sha256sum < "$path")
    [[ ${actual%% *} == "$digest" ]] ||
        { echo "Release digest mismatch: $name" >&2; exit 2; }
done <<< "$records"

if [[ $fetch == yes ]]; then
    mv -T --no-clobber -- "$root" "$destination"
    if [[ -e $root ]]; then
        echo "Release destination already exists: $destination" >&2
        exit 2
    fi
    trap - EXIT
fi

jq -cn --arg version "$version" --arg target "$target" \
    '{status:"verified", version:$version, target:$target}'
