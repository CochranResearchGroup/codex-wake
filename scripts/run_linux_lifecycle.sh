#!/usr/bin/env bash
# Stable updater entrypoint, retained outside the candidate selection.
set -euo pipefail
prefix=${CODEX_WAKE_INSTALL_ROOT:-$HOME/.local/share/codex-wake}
config="$HOME/.config/codex-wake/lifecycle.json"
if [[ ${1:-} == --config ]]; then
    [[ $# -ge 3 ]] || exit 2
    config=$2
    shift 2
fi
[[ $# -ge 1 ]] || { echo 'Usage: codex-wake-lifecycle [--config POLICY] OPERATION [ARGS...]' >&2; exit 2; }
state="$prefix/lifecycle/state.json"
if [[ -f $state ]] && jq -e '.attempt != null' "$state" >/dev/null; then
    previous=$(jq -er '.attempt.previous' "$state")
    [[ $previous =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]
    recovery="$prefix/releases/$previous/bin/codex-wake"
    [[ -x $recovery ]]
    if [[ $1 == reconcile ]]; then
        exec "$recovery" lifecycle --config "$config" "$@"
    fi
    if recovered=$("$recovery" lifecycle --config "$config" reconcile); then
        if [[ $1 == reconcile && $# == 1 ]]; then printf '%s\n' "$recovered"; exit 0; fi
        printf '%s\n' "$recovered" >&2
    else
        printf '%s\n' "$recovered" >&2
        exit 2
    fi
fi
# A completed activation can fail later, including at its launcher. Inspect it
# with the retained predecessor before depending on the candidate executable.
if [[ -f $state ]]; then
    previous=$(jq -er '.active.previous // empty' "$state" || true)
    if [[ -n $previous ]]; then
        [[ $previous =~ ^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$ ]]
        if verified=$("$prefix/releases/$previous/bin/codex-wake" lifecycle --config "$config" verify); then
            if [[ $1 == verify && $# == 1 ]]; then printf '%s\n' "$verified"; exit 0; fi
            printf '%s\n' "$verified" >&2
        else
            printf '%s\n' "$verified" >&2
            exit 3
        fi
    fi
fi
exec "$prefix/current/bin/codex-wake" lifecycle --config "$config" "$@"
