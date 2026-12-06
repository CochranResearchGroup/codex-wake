#!/usr/bin/env bash
# Independently read back package bytes from a GitHub draft before attaching signed metadata.
set -euo pipefail

if [[ $# != 4 || ! $1 =~ ^[1-9][0-9]*$ ]]; then
    echo "Usage: $0 GITHUB_RELEASE_ID SIGNED_RELEASE_DIRECTORY TRUSTED_PUBLIC_KEY CODEX_WAKE_EXECUTABLE" >&2
    exit 2
fi

repo=CochranResearchGroup/codex-wake
release_id=$1
root=$2
key=$3
wake=$4
verified=$("$wake" release-set verify --directory "$root" --trusted-key "$key")
version=$(jq -er '.version' <<< "$verified")
remote=$(gh api "repos/$repo/releases/$release_id")
jq -e --arg version "$version" '
    .draft == true and .tag_name == $version
    and (all(.assets[].name; . != "wake-release.json" and . != "wake-release.sig"))
' <<< "$remote" >/dev/null

staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT
cp -- "$root/wake-release.json" "$root/wake-release.sig" "$staging"
names=$(jq -er '.artifacts[].name' <<< "$verified")
while IFS= read -r name; do
    asset=$(jq -er --arg name "$name" '
        [.assets[] | select(.name == $name and .state == "uploaded")]
        | select(length == 1) | .[0].id | select(type == "number")
    ' <<< "$remote")
    gh api -H 'Accept: application/octet-stream' "repos/$repo/releases/assets/$asset" > "$staging/$name"
done <<< "$names"

"$wake" release-set verify --directory "$staging" --trusted-key "$key"
