# P281 | Automatic stock selection and native title capabilities

State: CLOSED
Owner: primary / ecochran76. Work item: #857; related #369. WIP: one lane.
Branch: fix/stock-follow-capabilities. Integrated PR858; deployed source5910a24f.

## Current State

PR858 merged and deployed5910a24f after two review blockers were reproduced and
fixed.19merged installed checks,9native checks on identical runtime source and
future-version SDK preview/apply/rollback PASS.436files/33dependency pins verified.
Nine launchers/four services switched;27native clients/30panes preserved. Six
physical title configs enabled for seven accounts with guarded receipts, shared
config deduplicated. Existing clients activate on next normal launch. No native
update, forced restart or live restore. deployment.json owns sanitized evidence.

## Scope and seams

load_build / ControllerBuilds list: ordinary global installer-managed stock
follows its registered installer current pointer, never arbitrary PATH. Preserve
explicit per-account pins, explicit pinned selection, and modified builds.
Use owned canonical package metadata and immutable content identity; bound caches.

IdentityConfiguration preview/apply: no version allowlist. Require a positive
native title capability signal and an invalid-item canary; preserve existing
custom item order, pin selection/bytes/config across apply. Native evidence must
come from actual title parsing; config/features listing accepts arbitrary strings
and is insufficient. No provider requests, production clients or credentials.

## Non-goals

No native download/update, release-manager redesign, live registration/settings
writes, client restart, provider turns, SSH/Windows parity claim or paid CI.

## Acceptance / definition of done

One red/green vertical slice at a time. Current build switches automatically;
old snapshots fail; per-account pins retain authority; invalid package/changed
selection/capability loss hold. CLI/API/MCP use current owner. Source-focused and
installed tests plus provider-free native acceptance. Keep first failures;
2probes per distinct hypothesis before reframe. At most one broad affected test
selection, then narrow failures only. Exact source/package/remote custody and
normal task-worktree removal at delivery. No implementation claimed until proven.

## Worker

/root/title_capability_probe read-only discovery, returned no valid direct CLI
capability probe: features and startup-config ignore invalid items; PTY attempt
inconclusive. Primary follows actual native TUI parser with geometry/terminal
responses. No worker edits; no duplication of its invalid CLI probes.

## Native capability seam / TDD receipts

Actual177.1 PTY startup with geometry, DA/cursor/color responses and F2 warning
view produces title identity plus singular rejected-canary warning. features/list
and startup config were negative controls: both accept invalid title items and
are NOT used as capability evidence. Existing session_bindings.identity_match
already resolves native29-character UUID prefix+ellipsis uniquely within scoped
native rows; no new binding heuristic added. No per-version source allowlist.

Successful probe cached per executable digest, max16entries; in-process executable
digest cache max32 and stat-generation invalidation. Cold probe8s output1MiB,
isolated no-credentials CODEX_HOME/custom offline model/proxy; no model input.
Configuration/permission pins remain rechecked; unavailable probe not cached as
unsupported. Separate cache lock avoids nested configuration lock deadlock.

Red1 missing old build -> green1 follows successive fixture versions. Red2
unseen version -> green2 actual capability, corrected fake-native syntax then
verified red against pristine installed version and green new source. Red3
unauthorized preview started native -> green3 admit before probe. A bounded6s
existing apply test caught initial nested-lock regression; separate cache lock
restores apply/rollback. Native probe metadata/preview files only, no live settings
or registration changed. Broader focused selection running; no pass yet claimed.

## Current qualification

Focused98PASS80.492s. Subsequent explicit-null tenant override regression red4
and green4 preserves denied registration instead of inheriting global stock.
Native cold capability probes PASS for explicitly pinned174 and177.1; initial
un-pinned comparison correctly followed177 twice and is retained as a harness
selection correction. Working stock source preview now supported177.1 without
manifest/config changes. No live apply, native update or client force-reload.

## Final delivery

Final cutover regression red5/green5 rechecks current context after capability
observation in preview and apply guards. Original98PASS is precursor evidence;
final installed16PASS13.367s and native9PASS31.729s bind f5590256. Actual stock
source preview supports177.1 without manifest/settings mutation; explicit native
controls support174/177. Positive capabilities are automatic, not an approved
release list. Candidate source/evidence ready for review. Hosted CI skipped.

## Authorized release | 2026-12-11

Operator requested PR review, merge and deploy. Review accepted R1 guest-clock
resource loop and R2 lingering child cleanup; both public red/green reproduced.
Existing kernel I/O fuse replaces sampled guest-clock deadline, without adding
a time service/bridge or claiming elapsed evidence. Cleanup force-stops the owned
group before reaping its leader. Source/installed/native delta validation follows.
