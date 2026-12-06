#!/usr/bin/env bash
# Verify an immutable release set through the anonymous consumer path.
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: $0 SIGNED_RELEASE_DIRECTORY TRUSTED_PUBLIC_KEY CODEX_WAKE_EXECUTABLE" >&2
    exit 2
fi

repo=CochranResearchGroup/codex-wake
root=$1
key=$2
wake=$3
verified=$("$wake" release-set verify --directory "$root" --trusted-key "$key")
version=$(jq -er '.version' <<< "$verified")
tag=$(jq -nr --arg version "$version" '$version | @uri')
remote=$(gh api "repos/$repo/releases/tags/$tag")
if ! jq -e --arg version "$version" '
    .tag_name == $version and .draft == false and .immutable == true
' <<< "$remote" >/dev/null; then
    echo "Expected a published immutable release: $version" >&2
    exit 2
fi

temporary=$(mktemp -d)
trap 'rm -rf -- "$temporary"' EXIT
targets=$(jq -er '[.artifacts[].target] | unique[]' <<< "$verified")
while IFS= read -r target; do
    "$wake" release-set fetch --version "$version" --target "$target" \
        --directory "$temporary/$target" --trusted-key "$key" > "$temporary/$target.json"
    cmp -- "$root/wake-release.json" "$temporary/$target/wake-release.json"
    cmp -- "$root/wake-release.sig" "$temporary/$target/wake-release.sig"
done <<< "$targets"
jq -s --arg version "$version" '{status:"verified", version:$version, immutable:true, targets:map(.artifacts[0].target)}' "$temporary"/*.json
