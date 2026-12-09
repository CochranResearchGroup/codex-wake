# Issue826 | Restore existing terminal tabs

State: OPEN
Owner: primary. Branch fix/issue826-in-place-restore. Base09c3d26b. Spec: https://github.com/CochranResearchGroup/codex-wake/issues/826

## Current State

Installed restore still duplicates layout. Existing alternate-screen shells are rejected; accepted placeholders are moved to extra tabs rather than retired. Duplicate names need batch one-to-one assignment. PR830 concurrently owns invoking-tab --here support; avoid incorporating its unmerged work or discarding it during later integration.

## Scope and acceptance

Implement normal in-place manual restore using public CLI acceptance on disposable native/tmux fixtures, preserving exact current title and window identity and tab count. Recreate only absent tabs; protect active processes and drafts; deterministic repeated-title assignment; idempotent and uncertain-launch reconciliation. No production batch effects during development. No inference/provider calls. Existing shell-input qualification may hold unsupported prompts explicitly rather than destroy input. Preserve main dirtywork and unrelated worktrees.

## TDD seams

Operator approved public restore command + disposable tmux assertions on exact tab count, titles and conversation placement; preview uses the same mapping. Extend existing provider-free installed native acceptance harness. Vertical1: existing uniquely titled idle shell at movedindex. Vertical2: duplicate title one-to-one. Vertical3: draft/busy conflicts and genuine missing destinations. Vertical4: restart/retry uncertain placement. Add only necessary fixture data; record red before green for each slice.

## Validation and custody

Use local checks, skip hostedCI. Record exact tested source, installed prefix, resource limits, no-provider counters and cleanup. One taskcheckout retained through source acceptance; release after verified clean remote custody. Nextcheckpoint after first red/green.
