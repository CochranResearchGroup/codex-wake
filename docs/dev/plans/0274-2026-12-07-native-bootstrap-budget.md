# P274 | Native observer bootstrap budget

State: OPEN
Work item: https://github.com/CochranResearchGroup/codex-wake/issues/811
Owner: ecochran76 / primary
Branch: fix/native-bootstrap-budget
Base: 2cad662db90e3669ea282dbb4b927e1522f6dbe8

## Current State

Cause reproduced and source correction tested. Production remains unchanged. The installed read-only feed sometimes fails500ms bootstrap; metadata population was93 in previous qualification and47 in this diagnostic. Timing separates connect/initialize from sequential thread/read cost. Exact receipts in docs/dev/evidence/plan0271/native-bootstrap-budget.json.

## Scope and acceptance

Use the caller's existing bounded metadata-discovery allowance for retained native bootstrap. Preserve strict peer/socket generation, metadata-only methods, complete baseline publication, smaller caller deadlines and loss/backoff behavior. No native prompts, session changes, account changes, transport/auth relaxation or new runtime owner. Incremental/pipelined discovery and production rollout are outside this bounded correction.

The existing public TabObserver regression uses a realUnixWebSocket reply delayed600ms. Red reported activity unavailable; green keeps qualified activity. One test0.899s then11affectedtests11.268s pass; pinned Ruff and diff checks pass. No new fixtureframework. Local latency injection reproduces500ms failure after20of47reads;2scompletes47. Without injection connect/initialize consume milliseconds and sequential reads dominate. An initial wrong unittest class selector was a harness error, corrected before behavioral red.

## Custody and next gate

Push corrective source and PR with preserved diagnostics. Activate only in a subsequent exact-package qualified correction to the current Cooper installation; other installations stay held. Two-second cap can still fail unusuallylarge/slowpopulations and does not establish scalable incremental bootstrap. Worktree owner primary; remove after clean pushed custody, retain branch/PR. No memory-write request.
