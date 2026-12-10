# P277 | Native session catalog and accurate terminal attachments

State: PLANNED
Owner: primary/coordinator. Work item: #837; related #826 unchanged.
Tracker: GitHub / CochranResearchGroup/codex-wake.
Custody: local documentation changes in dirty primary; no implementation branch.
WIP limit: one planning slice; implementation not started.

## Current State

Operator approved the public-operation test seam and seven-ticket graph.
Specification published at https://github.com/CochranResearchGroup/codex-wake/issues/837.
All seven child issues carry enhancement and ready-for-agent labels. Seven native
sub-issue links and nine native blocking links are verified by GitHub readback.
Initially unblocked frontier: #838 and #839. Existing #826 remains open/unchanged.
No implementation, configuration rollout, live restore, commit or deployment
was performed as part of specification/ticket publication.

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

Implementation: not started — each child must satisfy its public acceptance;
whole feature requires all seven outcomes, local validation, installed native
qualification and separately evidenced integration/deployment. Starting from
#838 and #839 is the next bounded action, not an instruction to skip blockers.

## Memory disposition

Unavailable: research atlas discovery returned ConnectTimeout and this client
has no Graphiti connector. No write attempted. Private publication receipt retained.
