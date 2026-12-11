# P280 | Reconcile persistent stores after device-number changes

State: CLOSED
Owner: primary / ecochran76. Work item: #854. WIP: one implementation lane.
Branch: fix/store-generation-recovery. Target: qualified branch, not deployment.

## Current State

TDD implementation and qualified branch delivery complete. Source3cd302f3;
92affected tests PASS121.508s, installed8PASS3.675s, real stdio preview/apply
PASS on disposable state.434source/package files match. Read-only source previews
for canonical stock and named profile succeed against actual legacy registrations.
No working-account writes, merge or deployment. Issue854 remains open pending
integration; evidence/plan0280/validation.json owns qualification and limits.

## Scope and seams

Public stores.reconcile.preview/apply (CLI/API/MCP), stores.resolve/register,
accounts.resolve and sessions identity-config. Keep logical store_id and home
contents. Current operation/grant targets retain device:inode. Linux persistent
store records may pin filesystem identifier plus inode; unsupported filesystems
keep conservative generation checks. Old registrations require explicit pinned
reconciliation; never infer replacement consent from a read or login.

Preview pins registry bytes, original record, current home metadata and persistent
identity. Apply rechecks under registry lock. Profile aliases resolve from config
without resolving a stale stock store. No authorization from preview alone.

## Non-goals

No live registry/config changes, native/client restarts, provider traffic,
restore execution, automatic title rollout, or unrelated refactoring.

## Acceptance and definition of done

One red/green slice at a time: legacy device-only recovery; future same-filesystem
remount; replacement/symlink/concurrent registry checks; downstream preview and
stale targets; CLI/catalog/admin authorization. Public seam tests, affected
existing suite, policy/whitespace, source receipt and remote branch custody.
Keep first failures. At most two diagnosis probes per unexpected failure before
reframe. No broad suite unless impact cannot be bounded. Hosted CI skipped.
Checkout owner primary; purpose isolated854 implementation; remove normally
once qualified branch/remote/checkpoint custody is verified. Preserve root main.

## TDD evidence so far

red-1 unsupported recovery -> green-1; red-2 device-only mismatch -> green-2;
red-3 CLI unavailable -> green-3; red-4 revoked grant published registry ->
green-4 guarded under lock; red-5 unexpected remote argument -> green-5.
Two stale-plan assertions initially recreated exactly the original registry and
therefore correctly remained valid; fixtures now start with actual legacy records
so migration changes the registry revision. Two earlier legacy-fixture failures
stripped unquoted keys but serialization quotes keys; corrected input verified.
No production guard weakened to satisfy these fixture errors.

Generated unified metadata was already behind main for catalog/bindings, tab
operations and schedule restoration. Standard regeneration carries their existing
contracts as well as the two new reconciliation operations; execution owners and
permissions for those existing operations are unchanged.

## Authorized release | 2026-12-11

Operator requested review, merge and deploy. Fixed review base0b87dc2a/head36228421.
Standards no blockers; SpecR1 authorized/locked snapshot mismatch reproduced red
and corrected by carrying exact authorization snapshot into reconciliation.
Release source/installed acceptance follows in evidence. Working-account effect
is bounded to exact package activation and supported snapshot-pinned reconciliation
of the existing unchanged homes; no native upgrade or title/client force-reload.
