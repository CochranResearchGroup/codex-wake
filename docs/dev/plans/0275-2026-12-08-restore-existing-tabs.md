# Issue826 | Restore existing terminal tabs

State: CLOSED
Owner: primary. Branch fix/issue826-in-place-restore. Base09c3d26b. Spec: https://github.com/CochranResearchGroup/codex-wake/issues/826

## Current State

Current-store correction merged PR835 at463fb086 and deployed immutable CLI
prefix0.22.0.dev45-463fb086. All421Pythonfiles match source/wheel/install and9CLI
links resolve correctly. Installed native acceptance PASS12.280s, zero provider
calls/owned leftovers. Default restore selects current usage with per-tab affinity;
shared-cwd ambiguity holds, explicit --state remains historical, interrupted
choice retries reuse the same client. Exact real-tab preview selects expected
newer work and preserves the busy obsolete client. Pane processes and monitor
unchanged; no production recovery launched. Bounded local delivery complete;
parent826 remote/app-owner scope remains open. Dirty main/codex-util preserved.

## Scope and acceptance

Implement normal in-place manual restore using public CLI acceptance on disposable native/tmux fixtures, preserving exact current title and window identity and tab count. Recreate only absent tabs; protect active processes and drafts; deterministic repeated-title assignment; idempotent and uncertain-launch reconciliation. No production batch effects during development. No inference/provider calls. Existing shell-input qualification may hold unsupported prompts explicitly rather than destroy input. Preserve main dirtywork and unrelated worktrees.

## TDD seams

Operator approved public restore command + disposable tmux assertions on exact tab count, titles and conversation placement; preview uses the same mapping. Extend existing provider-free installed native acceptance harness. Vertical1: existing uniquely titled idle shell at movedindex. Vertical2: duplicate title one-to-one. Vertical3: draft/busy conflicts and genuine missing destinations. Vertical4: restart/retry uncertain placement. Add only necessary fixture data; record red before green for each slice.

## Validation and custody

Use local checks, skip hostedCI. Record exact tested source, installed prefix, resource limits, no-provider counters and cleanup. One taskcheckout retained through source acceptance; release after verified clean remote custody. Nextcheckpoint after first red/green.

## TDD evidence checkpoint

Public seam: installed restore CLI, actual disposable tmux and pinned native client.
Final source 8fc04b38bf81180c442c6569c409115996b69705, installed /tmp/wake826-qa,
native SHA256 3ad531ae35b6619a9a6545d8d337aefb6efe9a63c7595da813a2c1e837944c1f.
Private evidence: /home/ecochran76/.local/state/codex-wake/qualification/issue826.
Final receipt final-native.json PASS, 39.797s within180s, zero provider requests,
zero owned process/environment leftovers and removed fixture namespace. No production effects.

Retained red/green pairs: red-single/green-single; red-duplicates/green-duplicates;
red-subset/green-subset; red-interrupted/green-interrupted; red-output/green-output;
red-explicit/green-explicit; red-input-race/green-input-race-ready;
red-unselected/green-unselected (all JSON in private evidence directory).
First input-race green attempt failed fixture readiness, retained separately;
explicit bounded binding readiness corrected the fixture at the same source.
Review by /root/integration_spec_review found unselected stale image evidence could
abort the batch. Reproduced FileNotFoundError via captured retired executable;
2f403e80 scopes expected failures to the affected row/group without weakening guards.

Final additional public selection/history regressions: contradictory INDEX:TITLE
reproduces missing ValueError, then passes after rejection; targeted placement
loses deliberate-close history, then passes after excluding ephemeral destination
from stable saved-tab identity. Exact commands and logs:
`PYTHONPATH=src /tmp/wake826-qa/bin/python -m unittest discover -s tests -p test_restore_selection.py`
(`/tmp/issue826-red-conflicting-qualified.log`, `/tmp/issue826-green-conflicting.log`);
matching `-p test_restore_history.py` uses red/green-history-target logs.
Initial selection attempt lacked system msgspec; qualified venv run reproduced
only the intended selector failure. First 3.11 selection named a nonexistent test
module; corrected list is recorded in final validation. These are harness errors,
not additional product regressions.

Final native command:
`CODEX_WAKE_STABLE_TIME_CONFIG=/home/ecochran76/.config/codex-wake/stable-time-client.json /tmp/wake826-qa/bin/python scripts/restore_selection_acceptance.py --in-place --binary /home/ecochran76/.codex/packages/standalone/releases/0.174.0-x86_64-unknown-linux-musl/bin/codex --catalog /home/ecochran76/.local/state/codex-wake/qualification/issue826/catalog.json --source 8fc04b38bf81180c442c6569c409115996b69705 --output /home/ecochran76/.local/state/codex-wake/qualification/issue826/final-native.json`.

Limits: focused Linux/tmux native qualification; no comprehensive suite, Windows,
SSH placement, application-owner deployment or production batch validation in this
slice. Hosted CI intentionally skipped. Prompt ambiguity holds conservatively.
Plan stays OPEN through integration/deployment; this checkout is source-only.

Final focused compatibility: Python3.12 installed/source selection19tests PASS2.792s;
Python3.11 selected25tests PASS2.722s using
`PYTHONPATH=src:tests /tmp/wake826-py311/bin/python -m unittest test_restore_selection test_restore_history test_restore_volatile_title test_restore_client_image test_manual_restore_placement test_tab_recovery test_tab_recovery_restored_slots test_environment_roster test_tab_destination_scope`.
Pinned Ruff0.14.2 `check --select F821,F822,F823 src scripts tests .codex/hooks`,
`python scripts/check_policy_wiring.py` and `git diff --check` PASS.
Remote origin/main readback remains base09c3d26b. Memory disposition unavailable:
reviewed project-cloud routing was unqualified, not a Graphiti service outage.

## Review handoff and custody

Draft PR https://github.com/CochranResearchGroup/codex-wake/pull/831 owns this
local placement slice. Remote branch fix/issue826-in-place-restore verified at
7feb639ae889ab73456e844e954e67f9b5dd5ff5 before this custody-only checkpoint.
Task checkout released after clean status, final remote SHA verification and
registered inventory readback. Branch retained unmerged. Main dirty work and all
unrelated checkouts remain untouched. Next action: reconcile PR830 overlap and
review PR831 before any merge/deployment. Plan and parent issue remain OPEN.

## Integrated review and TDD | 2026-12-08

PR830 source65c646ce merged by intent into PR831; preserved invoking-process
qualification, staged journal, split/job holds and TTY output recovery while
normal manual restore keeps exact existing names/counts. No favor-side merge.
Read-only reviewer /root/restore_integration_review reviewed a663961e against
09c3d26b. Standards0hard findings, duplicate-assignment smell nonblocking;
Spec2medium blockers accepted: --here assignment differed from batch and its
unrelated evidence exceptions escaped. Removed the duplicate resolver, retained
journaled original destination/staging reservations and per-tab evidence holds.
Native red-combined-assignment.json proves wrong conversation for current2;
green-combined-assignment.json retains a failed identity-key followup, corrected
at e558c9b5. Final normal fixture also verifies --here ignores the unrelated
retired executable. Integration-native-final.json PASS47.151s and
integration-here-final.json PASS22.322s, source99942cec. Both zero provider calls,
no owned processes/environment leftovers and fixture namespaces removed.

The first combined 3.11 suite exposed intermittent post-swap exit. Isolated
3.11/3.12 passed, but retained12-case diagnosis failed1 with swapped journal and
missing final result. Explicit post-cleanup SIGHUP makes the existing real tmux
placement regression deterministically fail (red-late-hangup.log), then pass
(green-late-hangup.log) after detached invoking recovery keeps SIGHUP ignored.
This corrects the race; pass-on-retry was not used to erase the first failure.
Final selected33 Python3.11 tests PASS10.208s. Selected46 Python3.12 PASS12.743s,
1opt-in PostgreSQL/network acceptance skip. Logs /tmp/issue826-combined-focused311.log
and /tmp/issue826-combined-focused312.log. Native invocation is the earlier exact
command with --in-place or --here-only, --source99942cec and integration final
receipt filename. Pinned lint, policy wiring and diff checks pass. Hosted CI
skipped. Curated summary docs/dev/evidence/plan0275/in-place-integration.json.

## Deployed closeout

Source and installed identity:5a4a1e074126685944689881beb318c528323684,
/home/ecochran76/.local/share/codex-wake/releases/0.22.0.dev45-5a4a1e07.
Wheel SHA2569e1a9a0f80b3cecfa12efe8fb53ce39924f2c7ef4703bd0002e264ac5560b44f.
Exact source/wheel/install comparison420files; preserved prior dependency pins.
15installedfocusedtests PASS1.862s, pip dependency validation PASS. `restore --all
--preview --json` before cutover and readable preview after cutover confirm the
current roster and compact result. Qualified native source is byte-identical to
the merged source, as confirmed by `git diff origin/main 99942cec -- src scripts
tests pyproject.toml` (empty). No repeat comprehensive/native suites needed for
an identical code/dependency environment. Hosted CI skipped. Current monitor
keeps09c3d26b because formatting and monitor modules are unchanged in this slice.

Curated receipt: docs/dev/evidence/plan0275/deployment.json. Private staging,
cutover and rollback receipts: qualification/issue826 under user Wake state.
Task worktree is removed after final docs PR remote custody verification. All
unrelated dirty main files and unrelated worktrees are preserved. Memory
unavailable: liveGraphitihealthy, but reviewed Wake cloud routing unqualified.

## Reboot/store followup | 2026-12-09

Owner primary; branch fix/issue826-reboot-home basedd963653f. Reused bounded local
lane checkout for this demonstrated issue826 continuation; remove after remote
custody. Installed5a4a1e07 holds exactfd1 with recovery_home_changed. Read-only
red-preview.json reproduces the exact user symptom. Saved device2096/inode44549,
currentdevice2112/inode44549; operator confirms reboot. Direct native thread read
returns the identical namespace, conversation and project root. Latest roster
has shell-only evidence, so selecting latest would lose the exact saved binding.

Operator clarified authority: the exact session in the selected home's store is
sufficient; changing provider login or replacing/moving filesystem storage must
not invalidate stored conversations. Remove the filesystem-generation veto from
exact recovery; retain native thread/namespace/root and immutable-client checks,
and all process/draft/placement guards. Do not rewrite historical rosters or
rebind accounts. Public regression seam: installed native fixture --home-store-only
captures old device+inode values and verifies exact in-place resume/repeat via
current store. Production proof is original savedfd1 preview before any effect.

### Clarified contract and qualification

The operator explicitly supersedes the prior physical-home substitution rule:
if the exact session exists in the selected home's store, a reboot, storage
replacement or changed provider login is not disqualifying. Recovery therefore
uses the existing exact native thread read and namespace/project-root comparison,
not stat device/inode equality. No history rows are rewritten. The immutable
native executable and all attachment/process/draft/placement guards remain.
The prior unavailable-native-store fixture now asserts missing evidence, not an
inode-derived refusal. New native --home-store-only red reproduces the original
hold, green-native.json PASS10.477s, missing-exact-ID hold and repeated restore
reuse the same client; zero provider calls and no owned leftovers. Sourceb7864f79.
27selected3.12tests PASS8.287s, Ruff0.14.2 undefined-name lint, policy wiring and
diff checks PASS. Source red/green and original previews are retained under
user-state qualification/restore-home-20261209. Curatedstore-recovery.json owns
review/results; no comprehensive or Windows claim. Hosted CI skipped.

### Store correction deployment

PR833 merged09d2fe3eac1e5e4ecf16275a6c7b2c5f27509268, installed immutable prefix
/home/ecochran76/.local/share/codex-wake/releases/0.22.0.dev45-09d2fe3e.
Wheelbb28af2b15da6e384abe2dc50d650c36f2d49c2fa3743fe8ec8b5c5cf65aff73;
420sourcefiles match. Installed --home-store-only PASS9.323s, exact stored session
resume after device+inode change, idempotence and missing-ID hold, no providers
or owned leftovers. Original saved-tab deployed preview qualifies exactly;
no production restore launched. All9CLIlinks verified, oldprefix/rollbackmanifest
retained, pane processes and monitor unchanged. Curatedstore-deployment.json;
private qualification/restore-home-20261209 preserves first failures and readbacks.
Source/mock/Windows/comprehensive boundaries remain explicit. Task checkout
removed after final documentation custody; dirty main/unrelated worktrees kept.
Memory unavailable: no qualified reviewed Wake project route in this session.

## Session-recency correction | 2026-12-09

Owner primary; branch fix/issue826-session-recency basedd6b10211, same bounded
local lane checkout retained for actual implementation then removed after remote
custody. Preserve dirty main and dirty ../codex-util; consume codex-recent as a
read-only CLI, do not duplicate its database query or edit that repository.
Original red-pinned-selection.json proves default restore selects the Dec6
conversation despite239recorded states containing the intended Dec8binding.
Pinned historical snapshot outranks subsequent per-tab observations. Separately,
--here could not map renamed codex to savedssvps after a new server generation.

Operator clarifies the session store's actual recent usage must inform the right
session, and several tabs share soylei-website. The current codex-recent --json
contract returns metadata in most-recently-updated order for the selected
CODEX_HOME/cwd. Consume that order; do not sort roster guest-wall timestamps.

Default selection will overlay historical geometry with a current-store candidate
chosen using that tab's same-generation/window binding lineage and exact distinct
session-name evidence. A directory with one logical tab can use its newest
interactive session; shared directories require tab-specific evidence and distinct
one-to-one session assignments. Unresolved evidence/ties hold with explicit reason;
never silently fall back to a stale pinned conversation. Explicit --state retains
exact historical semantics. Both --here and batch use the same resolved sessions.
A changed display title may use an otherwise unique saved index+cwd destination
only after exact surviving/title assignments reserve their windows. Existing
process, draft, ownership, missing-thread and immutable-build guards stay in force.

One bounded history/catalog read per command, cached per home/cwd; no periodic
monitor scan or model/provider request. codex-recent failure or absence holds
selection rather than guessing; no private session names or transcripts in Git.
Public seam: existing installed real native/tmux acceptance plus real codex-recent
for newer same-tab binding despite stale pin, same-cwd peer separation, renamed
invoking tab, explicit historical override, preview/apply consistency and repeat.


### Qualification and review

Source97be14fb. Current-store selection is bounded and manual-only. Fresh actual
terminal context prevents a historical one-tab pin or stale monitor snapshot
from claiming another same-directory tab. Independent matching names can qualify
ownership; conflicting lineages and newer unassigned work hold instead of numeric
order assignment or stale fallback. The existing recovery journal retains exact
selected panes and logical tab role before launch; interrupted store-only retry
reuses its owned staged client. Legacy receipts remain readable.

One bounded Spec review found historical single-tab and overlapping-lineage
ownership defects. Both reproduced through installed native CLI and now pass;
primary Standards review has no outstanding blocking findings. Additional
red/green probes cover stale actual-terminal context, renamed post-reboot --here,
unassigned newer sessions and interrupted store-only choice. Six focused installed
journeys pass with zero provider calls and zero owned leftovers;43selected unit
checks PASS7.564s. Ruff0.14.2 undefined-name checks, policy wiring and diff checks
pass. A legacy journal unit failure was retained and corrected before final pass.
Source-parity rejection during the last harness sequence was an integrity gate,
not a product pass; corrected immutable-source compatibility run passed.

Curated session-recency.json owns exact source/checks/bounds. Private first-failure
and final receipts remain in qualification/restore-newest-binding-20261209. No
comprehensive/Windows claim. Newer-lineage fixture records a real native session
through the public roster observation seam; direct duplicate-native-name launch
readiness was not qualified. Hosted CI skipped. Awaiting merge and CLI deployment;
production old client must be exited manually before exact newer resume.


### Current-store deployment and custody

PR835 merged463fb0865186c96c661d5c22b8d7a32d63de1976. Wheel
b61a22f5d98d95b6bcf4af4fd370b9f24e8eb8989d94ec28532187190f12e57f,
all421Pythonfiles compare equal to exact source and immutable installation.
Installed native newer/peer/reboot/idempotence acceptance PASS12.280s. All9CLI
links switched; rollback prefix/link manifest retained. Production preview selects
expected newer stored work and holds the active older client. Fleet preview:
8held,3alreadyattached,18to restore,1uncertain,5layouts present. No live restores,
provider requests, native lifecycle calls or service restarts. Monitor and pane
processes unchanged. Curatedsession-recency-deployment.json records the boundary.

Source branch custody verified at4c72cb7c and remote main463fb086. Task checkout
cleanup follows deployment-documentation custody; generated codex-util graph
removed while user modifications remain. Memory disposition unavailable: no
reviewed qualified Wake cloud route/connector available; machine-readable
non-write receipt retained privately. Hosted CI skipped; local checks qualify.
