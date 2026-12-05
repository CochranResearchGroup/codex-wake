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

releases="$HOME/.local/share/codex-wake/releases"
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
tar -xzf "$temporary/input/$wake_name" --no-same-owner -C "$staged"
mkdir -- "$staged/codex"
tar -xzf "$temporary/input/$codex_name" --no-same-owner -C "$staged/codex"
for file in bin/codex-wake codex/bin/codex; do
    [[ -f "$staged/$file" && -x "$staged/$file" ]]
done
for role in hub spoke; do
    [[ -f "$staged/share/systemd/user/codex-wake-$role.service" ]]
done
mkdir -- "$staged/release-metadata"
cp -- "$temporary/input/wake-release.json" "$temporary/input/wake-release.sig" "$staged/release-metadata/"
mv -T --no-clobber -- "$staged" "$destination"
if [[ -e $staged ]]; then
    echo "Release already staged: $destination" >&2
    exit 2
fi
jq -cn --arg version "$version" --arg target "$target" --arg directory "$destination" \
    '{status:"staged",version:$version,target:$target,directory:$directory}'
