#!/usr/bin/env bash
# Stage a pinned Wake/Codex pair below the service owner's home.
set -euo pipefail
umask 077

fetch=no
if [[ ${1:-} == --fetch ]]; then
    fetch=yes
    shift
fi
if [[ $# != 3 ]]; then
    echo "Usage: $0 [--fetch] RELEASE_DIRECTORY TRUSTED_PUBLIC_KEY EXACT_TAG" >&2
    exit 2
fi

source_dir=$1
key=$(realpath -- "$2")
version=$3
verifier="$(dirname -- "$(realpath -- "$0")")/verify_linux_release_set.sh"

if [[ $fetch == yes ]]; then
    verified=$("$verifier" --fetch "$source_dir" "$key" "$version")
else
    verified=$("$verifier" "$source_dir" "$key" "$version")
fi
target=$(jq -er '.target' <<< "$verified")
manifest="$source_dir/wake-release.json"
wake_name=$(jq -er --arg target "$target" '.artifacts[] | select(.target == $target and .component == "wake") | .name' "$manifest")
codex_name=$(jq -er --arg target "$target" '.artifacts[] | select(.target == $target and .component == "codex-modded") | .name' "$manifest")
for name in "$wake_name" "$codex_name"; do
    [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]
done

prefix="$HOME/.local/share/codex-wake"
trust="$prefix/trust/release.pem"
if [[ -e $trust ]]; then
    cmp -s <(openssl pkey -pubin -in "$trust" -outform DER) <(openssl pkey -pubin -in "$key" -outform DER) || {
        echo 'Release key differs from installed trust; use a verified key transition.' >&2
        exit 2
    }
fi
releases="$prefix/releases"
destination="$releases/$version"
mkdir -p -- "$releases"
if [[ -e $destination || -L $destination ]]; then
    echo "Release already staged: $destination" >&2
    exit 2
fi
temporary=$(mktemp -d -- "$releases/.stage.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT
mkdir -- "$temporary/input" "$temporary/release"
cp -- "$manifest" "$source_dir/wake-release.sig" "$source_dir/$wake_name" "$source_dir/$codex_name" "$temporary/input/"
"$verifier" "$temporary/input" "$key" "$version" >/dev/null

staged="$temporary/release"
tar -xzf "$temporary/input/$wake_name" --no-same-owner --same-permissions -C "$staged"
mkdir -- "$staged/codex"
tar -xzf "$temporary/input/$codex_name" --no-same-owner --same-permissions -C "$staged/codex"
# Match the updater's tar data-filter normalization for signed group-writable
# builder outputs; both installation paths must produce the same inventory.
chmod -R go-w -- "$staged"
for file in bin/codex-wake codex/bin/codex; do
    [[ -f "$staged/$file" && -x "$staged/$file" ]]
done
for role in hub spoke; do
    [[ -f "$staged/share/systemd/user/codex-wake-$role.service" ]]
done
mkdir -- "$staged/release-metadata"
cp -- "$temporary/input/wake-release.json" "$temporary/input/wake-release.sig" "$staged/release-metadata/"
# Match lifecycle staging even when metadata arrived via executable DrvFS files.
chmod 600 -- "$staged/release-metadata/wake-release.json" "$staged/release-metadata/wake-release.sig"
mv -T --no-clobber -- "$staged" "$destination"
if [[ -e $staged ]]; then
    echo "Release already staged: $destination" >&2
    exit 2
fi
mkdir -p -- "$prefix/trust"
if [[ ! -e $trust ]]; then
    install -m 600 -- "$key" "$trust"
fi
jq -cn --arg version "$version" --arg target "$target" --arg directory "$destination" \
    '{status:"staged",version:$version,target:$target,directory:$directory}'
