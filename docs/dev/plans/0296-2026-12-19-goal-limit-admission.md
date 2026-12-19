# P296 | Remove repeated goal-limit checks

State: OPEN

Work item LOCAL-P296. Owner primary / ecochran76. Priority normal.
Ticket state IN_PROGRESS. Branch research/896-access-model. Independent of #896.
Decision source: operator review of finding 01 on 2026-12-19.
Operator confirmed that every caller must retain exactly the same access.
Compare allow and deny outcomes per verb and grant kind against the base.
The accepted change to MCP error wording does not change authorization.

## Current State

At 82e9ac63 the MCP adapter reads policy, checks host-delegated callers
and can reread policy after an exception to choose a CLI fallback.
Goal supervision already reads the grant. Its enroll and diagnose paths
verify host-delegated callers, but show relies on its caller. Notices use
show.

Implemented locally on the research branch. The MCP branch fell from
66 to 61 lines. All 209 focused tests passed after the fourth review repairs.
Permission activation during routing fails closed without verified identity.
A pending guard revision stays held until acknowledged. Reconcile storage
failures after attempted writes. Clock and socket waits share the call budget.
Successors use one policy read and independently validate the inherited
allocation, refusing a policy change during selection. Explicit grant
identifiers use the CLI argument rules. The enrollment receipt precedes
activation publication. Timeout can leave an allocation without a receipt
or a receipt with an unavailable notice. Reconcile before any retry.
See RUNBOOK.md for test commands and limits. Review and integration remain.

## Scope and sequence

1. Exercise show, readiness and notices through MCP. First make show own
   required caller verification before any early return, including a missing
   receipt. Pass native context through every relevant call. Trace explicit
   caller grants separately. The adapter currently verifies identity for
   diagnose and notices even for explicit grants, while diagnose at
   goal_supervision.py:589 checks only host-delegated grants. Preserve the
   existing requirements for each verb inside goal supervision before
   deleting either adapter check. Test refusals before and after deletion.
2. In mcp_server.py:646-710 keep the host scope guard and narrow the
   shared pre-check to watcher-status and start-watcher. Retain their
   grant and identity checks. Route ordinary set and show for both grant
   kinds straight to enroll and show in process. Delete the speculative
   grant read, repeated verification, exception-time policy reread and
   explicit-grant CLI subprocess. Use the existing explain_error format
   for both. Changed explicit-grant MCP error text is accepted.

## Non-goals

Leave the permission-enforcement branch, recovery, enable and disable
routing, CLI entry points, accounting, ceilings and unrelated caller checks
alone. No new class, module, cached grant, deployment or live watcher.

## Acceptance criteria

- For both grant kinds cover missing, valid and changed grants. Replace
  policy between requests and prove the second uses the new policy.
  Denied or malformed requests never retry by CLI or change enrollment.
- Count one grant read and one required caller verification per admitted
  request on the simplified path. Cover absent and mismatched metadata,
  allocation selection, both watcher verbs and permission routing.
  Keep existing success payloads and refusal status. Test with disposable
  roots and a subprocess spy, including notices through show.
- Compare the goal-limits branch to the base. It must be shorter with
  no new routing layer. Record before and after counts and test commands.

## Definition of done

Record red then green MCP tests, goal supervision, notices, watcher and
permissions regression results against the exact commit in RUNBOOK.md.
Review the diff for retained checks and update plan state on integration.
