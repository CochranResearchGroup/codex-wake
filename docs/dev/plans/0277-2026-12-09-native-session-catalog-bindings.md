# P277 | Native session catalog and accurate terminal attachments

State: CLOSED
Owner: primary/coordinator. Work item: #837; related #826 unchanged.
Tracker: GitHub / CochranResearchGroup/codex-wake.
Custody: feat/spec837-native-bindings based4b9408a9; separate issue839 worker lane.
WIP limit: three substantive implementation lanes; primary final validation/closeout only.

## Current State

Implementation, installed acceptance and authorized deployment are complete.
PR #852 merged bfe792e1 and immutable package is active; deployment.json owns
service continuity, package parity and guarded identity-configuration limits.
All seven children #838-#844 are closed. Exactly one broad two-axis review and one
post-review TDD invocation completed; R1-R3 resolved, nonblocking R4 retained.
Comprehensive4750b4ce PASS3117tests/16skips/1802.364s with unchanged source.
Its failed predecessor4d45c5ba remains retained, never relabelled as passing.

Final product5bb7c8b3 fixes completion-audit decision19: an unchanged historical
pin defers to ambiguity reconciliation when newer work is unassigned. Maintained
red observed before correction; focused23PASS8.537s; installed native17PASS56.244s
with zero provider requests/owned leftovers. Only one runtime file changed after
the comprehensive snapshot. This later source has affected-surface qualification,
not a second comprehensive pass. See evidence/plan0277/final-validation.json.

Current observer5ccdc33e nativePASS9.353s;40tabs/two-client idle/change resource
measurements remain within frozen gates. Catalog/configuration/launch/correction
transport and native owners retain their recorded independent qualification.
No production config/client/service effect, main merge, native rebuild or hostedCI.

Final tracker readback, exact remote custody and normal task-checkout cleanup are
closeout actions; goal remains active until these finish. Dirty main/unrelated
worktrees remain preserved. Allocation01:37:56Z Dec10, hard ceiling04:37:56Z;
checkpoint reserve04:30Z. Memory disposition unavailable, no write attempted.

## Scope and authority

GitHub specification #837 owns problem, solution,40user stories, implementation
and testing decisions, acceptance scope and exclusions. Child issues own their
acceptance and native blockers. This plan owns execution status/evidence only;
previous complete draft bodies remain in private planning provenance rather
than as competing active specification text.

Research: docs/dev/notes/0012-2026-12-09-session-tab-binding-research.md.
Glossary authority remains GLOSSARY.md. Native source feasibility was checked
against0.174.0; installed Wake baseline463fb086 still depends externally on
codex-recent. Publication does not implement its intended removal.

## Execution graph

- #838: Integrate the native conversation catalog across CLI/API/MCP and restore. Blocked by: none (initial frontier).
- #839: Observe live conversation IDs and expose terminal binding history. Blocked by: none (initial frontier).
- #840: Record and confirm Wake-managed launch-to-tab associations. Blocked by: #839.
- #841: Roll out stock identity reporting safely across registered homes. Blocked by: #839.
- #842: Preview and apply explicit terminal binding corrections. Blocked by: #838, #839.
- #843: Keep binding observations accurate through disconnects with bounded overhead. Blocked by: #839.
- #844: Restore confirmed per-tab conversations and intentional mirrors idempotently. Blocked by: #838, #840, #842, #843.

Configuration rollout #841 is not a code dependency of final restore #844:
private native acceptance can use already configured clients. Whole-spec
completion nevertheless requires all seven child outcomes, including rollout.
No horizontal fixture-only or speculative broad refactor ticket is required.

## Scope boundaries and non-goals

Integrate an internal saved-session catalog across CLI/API/MCP/restore; observe
stock client identity and transitions; record Wake launch confirmation; preserve
intended multiple terminal views; provide safe registered-home title setup and
manual correction; reconcile reconnects with bounded cost; restore per-tab work
idempotently. Existing SSH/application-owner boundaries remain explicit.

No native rebuild, forced running-client reload, automatic reboot execution,
transcript-only identity authority, broad transcript harvesting, paid hosted CI,
new SSH route registration, unqualified Windows correlation or nested multiplexers.

## Operator-confirmed validation seam

Extend existing public-operation and installed native/tmux acceptance journeys;
verify registered API/MCP parity through shared operation contracts. Test
observable identity, scope, provenance, layout counts, retry behavior and resource
limits. Avoid helper-mirroring tests and a parallel matching harness. Source
fixtures are not installed acceptance; research feasibility is not implementation
acceptance. Preserve first failures and run local checks instead of hosted CI.

The40story spec and seven individual draft bodies, creation/readback receipts,
relationship receipts and exact verified graph are preserved privately under
qualification/session-tab-binding-20261209/planning-drafts. No production
transcripts or credentials were published.

## Definition of done

Planning/publication: achieved — approved spec and all seven labelled child
issues exist; native hierarchy/blockers match the approved acyclic graph;
#826 unchanged; local plan and research pointers reconciled.

Implementation: source and installed acceptance achieved for all seven children.
Integration branch is qualified by local checks and installed native journeys.
Production merge/deployment and broader #826 remote scope remain separate; they
are not claimed or authorized by this allocation.

## Memory disposition

Unavailable: research atlas discovery returned ConnectTimeout and this client
has no Graphiti connector. No write attempted. Private publication receipt retained.


## Integration ledger | allocation2026-12-10

| Ticket | Blockers | State | Owner / branch | Evidence |
| --- | --- | --- | --- | --- |
| #838 | none | tracker-closed / validated | primary / feat/spec837-native-bindings | 2b3df7fb; catalog-native-internal.json PASS16.620s; installed transport checks PASS |
| #839 | none | tracker-closed / validated | /root/issue839; integrated25c85b05 | binding-integration-final.log; bindings-integrated-native.json PASS5.201s; installed parity PASS1.204s |
| #840 | #839 | tracker-closed / validated | integrated fcb07bc1 | issue840-launches.json; native13PASS14.114s |
| #841 | #839 | tracker-closed / validated | integrated e994fc4f | issue841-identity-configuration.json; native PASS13.747s, installed transport parity |
| #842 | #838,#839 | tracker-closed / validated | primary / feat/spec837-native-bindings | issue842-corrections.json; native PASS8.122s, installed3PASS4.969s |
| #843 | #839 | tracker-closed / validated | integrated fcb07bc1 | issue843-continuous-binding-observer.json; integrated native PASS7.615s |
| #844 | #838,#840,#842,#843 | tracker-closed / validated | primary | issue844-restore.json;13native checks PASS37.486s; reboot PASS20.563s |

Base/review fixed point4b9408a924ce879e758b6ac049696897644bc91c. Review invocation
count1; final remediation invocation count1. Ordinary ticket regression cycles
are separate from the one post-review remediation pass. Exact logs and allocation
control retained in private qualification/spec837-implementation. Current goal
remains closing all seven tickets plus final review/remediation, not a narrower
partial outcome. Track source/integrated/validated/tracker-closed separately.


### #838 qualification

Internal native catalog replaces executable lookup and subprocess use in restore.
Public CLI red observed before parser/reader implementation. Focused14checks
PASS4.183s; command-contract selection4checks PASS4.532s; installed catalog
CLI/MCP/authenticated-operation parity plus namespace/version/cursor/unavailable
checks2PASS3.114s. Existing installed native recent recovery journey PASS16.620s
with codex-recent absent from PATH: correct newer per-tab choice, same-cwd peers,
historical override and renamed post-reboot destination. Zero provider requests
and owned leftovers. First native attempt retained: the old acceptance helper
itself required the external utility, so the helper now invokes the public
internal catalog. This was a test-harness dependency, not a product fallback.
Initial API parity test assumed the wrong envelope; corrected to the actual
public response (catalog fields plus transport actor metadata). Source2b3df7fb;
followup acceptance/docs commit pending. No production install/deployment.


### #839 integration qualification

Worker0dc0acd8,bb52c58d,63cd739e integrated serially; integration25c85b05.
Dedicated CLI/MCP/authenticated API binding inspection/history registered through
one request owner, host-owned endpoint/socket routing and scoped protected reads.
Native forks retain forkedFromId/sessionId separately. A replacement-client
inherited-title race was reproduced and fenced using initial-process evidence;
later same-process switches ignore launcher argv. Legacy name/cwd inference
remains weaker; confirmed observation provenance is explicit, not daemon attestation.
Installed integrated native journey PASS5.201s with9checks: shared-project IDs,
/new,/resume,/fork, intentional mirrors, duplicate names, exit/history preservation,
new process generation and unchanged tab names/count. No providers/owned leftovers.
Installed transport parity PASS1.204s. Focused integration log retained. First
worker fixture readiness failure, missing lineage-field failure and inherited-title
race remain in private issue839 receipts; no failure was erased by a rerun.
#839 dependents now eligible after exact integrated validation, not merely the
worker's earlier claim. Main/deployment remain separate. Final broad review count0.

### #842 qualification

Explicit operator corrections expose candidates/preview/apply through CLI/API/MCP,
retain supersession/idempotency history and refuse contradictory live identity.
Installed native9-check journey PASS8.122s on1bebd213, installed transport checks
3PASS4.969s. Draft, names and window counts preserved; no providers/leftovers.
Selected conversation and physical target pin preview, so unrelated store updates
do not invalidate operator intent. Source red and green retained. Correction
records recovery intent only; #844 consumes it after all blockers validate.
Evidence: docs/dev/evidence/plan0277/issue842-corrections.json. No deployment.

### #840 and #843 integration qualification

Managed/private launch journal source and retained observer integrated serially.
Shared harness conflicts resolved by preserving all independent modes. Installed
public sessions open --intent plus13 native launch checks PASS14.114s; integrated
observer reconnect/restart/tmux loss/shell exit journey PASS7.615s. Installed
transport3checks PASS5.291s includes launch provenance through CLI/API/MCP.
Source-focused18PASS5.356s. Native resource fixture:40tabs with two active native
clients, frozen20idle/10change workload; CPU, disk and corroborated/proc RSS gates
pass. Raw initial getrusage anomaly retained; no40-native-client claim. Exact
terminal command counts not instrumented; existing terminal owners reused.
Zero providers/owned leftovers. No production installation. #844 now eligible.

### #844 qualification

Scoped durable identities and explicit corrections supersede legacy recency. A
shared terminal generation digest connects observer and roster evidence. Journal
identity includes the intended attachment; legacy incomplete journals retain
original custody. Existing native-client scope, shell input and ownership checks
remain. Native13checks PASS37.486s at1b179566; legacy renamed/reboot journey
PASS20.563s, focused33PASS6.498s. Mirrored views retain two clients and duplicate
names; only a genuinely missing tab is recreated. Interrupted staging retry
reuses the surviving client. Drafts and conflicting work held without extra tabs.
Zero providers/owned leftovers. First source/native failures retained and
classified in private receipts. Comprehensive suite running separately; final
whole-spec broad review/remediation not yet invoked. No production deployment.

## Final review/remediation qualification

Canonical evidence: docs/dev/evidence/plan0277/review.md and
postreview-qualification.json. Final product source4d45c5ba is frozen while the
comprehensive suite executes; source manifest comparison gates its PASS. Earlier
pre-review suite was intentionally interrupted before product remediation and
retained as partial evidence, never a passing result. Parent #837 remains open
until final validation and closeout. #826 remains unchanged.

## Final-suite reconciliation |03:46:53Z

First comprehensive source4d45c5ba completed3117tests in2114.549s: five failures,
16skips, source unchanged. Preserved as private verified-unit-result.json/log.
Exact blocker loops repaired synthetic-reader contract, baseline planning header,
shell-only discovery deadline and baseline revocation-fixture timing isolation;
runtime job timeout code unchanged. Focused primary4PASS7.859s, observer7PASS
7.920s, background2PASS1.381s; current observer nativePASS9.353s. A controlled
6s release delay reproduced the original5s timeout;30s fixture ceiling isolates
revocation from the separately tested actual runtime bound. An intermediate
unknown diagnostic remains retained without a proven cause.

New coherent comprehensive run is validated-unit-result.json/log at4750b4ce;
RUNNING, no pass claimed. The earlier verified result is FAILED, not current.
Review/TDD invocation counts remain1/1; exact final-suite corrections extend
the same remediation. No new broad review, production effect or hostedCI.


## Final source qualification | 2026-12-10

Final-validation.json records comprehensive4750 PASS and the narrow5bb7c8b3 delta
separately. The completion-audit stale-pin counterexample is now an installed
17-check journey, including exact historical override, mirrored views, moved tabs,
replacement chains, held drafts and idempotent crash retry. Focused public tests
cover live unchanged, historical unchanged and switched identities across moved
locations. First incorrect test-module selection is retained as a harness command
error; the corrected23-test selection passes. No full-suite result is claimed
for5bb7c8b3. Review/TDD counts remain1/1. Final custody/cleanup receipt is private.

## Authorized release packet | 2026-12-10

The operator requested PR review, merge and deploy. Current main5d43fd23 carries
already-deployed847/849 scheduled restoration fixes; both are preserved. Combined
source106PASS101.908s; latest schedule carry56PASS51.078s. Native17restore checks
PASS153.755s with complete capture barriers, observer/resource PASS21.396s and
final catalog/reboot PASS50.603s. Resource gates unchanged. Catalog851 exposed a
real1.1GB-store full sort; existing-index partition reads preserve nullable ms
ordering/cursors, reduce two-page VMwork159000 to <=6000, and restore successful
readonly real-store listing. Affected27PASS34.213s; installed transport5PASS13.183s.
First native/capture failures and exact uncertainty remain in release-validation.

Release code is qualified for PR; activation must bind exact merged source,
immutable prefix,33preserved dependency pins and service/client readbacks. Two
production identity-title previews remain held due old registered-home generation
records; no silent repinning/profile write. Existing clients are never restarted
to force identity reporting. Activation state/limits: release-validation.json.

## Deployment | 2026-12-10

PR852 merged bfe792e1; nine CLI links and four Wake services activated with
433source files and33dependency versions verified. Exact merged package native
journey PASS44.267s, zero providers/owned leftovers. All25native client births and
31pane identities preserved. Controller ready, monitor complete, connector public
discovery200/anonymous MCP401. Fresh global stdio553tools and catalog read PASS.
Existing31bindings remain unknown/exact_identity_unavailable; identity-title setup
is held stale_target by pre-reboot store registrations. No repinning, profile
write, native upgrade, forced client restart or live restore. Previous package
and service-file rollback retained privately. See evidence/plan0277/deployment.json.
