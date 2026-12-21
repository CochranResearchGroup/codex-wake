# P298 | Automatic enrollment and live wake setup

State: OPEN (Windows qualification pending, PR #925)
Work item: LOCAL-P298. Related issue #742. Owner: ecochran76 / primary.
Priority: high. Ticket state: #918 and #924 OPEN. #919–923 and #926–928 CLOSED.
Design branch: docs/298-automatic-wake-recovery. Base: 955a1d30. User authorized three concurrent slices with one integration owner on feat/p298.

## Problem Statement

An operator can ask Wake to reopen a conversation after reboot and still have
to supply a private recovery profile. Even an enrolled conversation can lack
that profile. A healthy monitor alone tells the operator little about whether
a closed tab can return. Asking a new session to identify itself before its
first turn also creates an unnecessary dependency for operator-opened sessions.

## Solution

Enroll at the earliest reliable point for each session origin. When the
operator requests a live wake, Wake prepares recovery from verified host
evidence and reports what it can restore. The request authorizes that setup
without file edits, CLI commands or another approval. Closing the tab leaves
the wake in place.

## User Stories

1. As an operator, I want to open an empty client without starting a synthetic turn, so that opening a tab creates no work.
2. As an operator, I want my first verified turn to enroll the conversation automatically, so that I never have to request enrollment.
3. As an operator, I want to request recovery in that same turn, so that no warm-up interaction is needed.
4. As an operator, I want Wake-created conversations enrolled before assignment, so that the new agent need not call back to establish identity.
5. As an operator, I want an interrupted creation reconciled, so that I do not get duplicate sessions.
6. As an operator, I want confirmation that the assignment started, so that an open window cannot be mistaken for progress.
7. As an operator, I want a resumed conversation to retain its managed identity, so that changing panes or processes preserves continuity.
8. As an operator, I want explicit unenrollment honored, so that restarting a client respects my decision.
9. As an operator, I want one-shot file wakes to prepare recovery automatically, so that a reboot check can reopen my tab.
10. As an operator, I want recurring live wakes to use the same setup, so that schedules need no separate configuration.
11. As an operator, I want separate saved, monitor-armed and restoration-ready results, so that I can see what remains blocked.
12. As an operator, I want two conversations in the same directory distinguished, so that only the intended conversation receives input.
13. As an operator, I want a moved or renamed live tab reused, so that recovery respects my layout.
14. As an operator, I want a lost terminal recreated with the saved title and placement when possible, so that I can find my work.
15. As an operator, I want busy tabs preserved and actual placement reported, so that recovery never displaces other work.
16. As an operator, I want uncertain deliveries held for reconciliation, so that an interrupted launch cannot repeat my assignment.
17. As an operator, I want cancellation and deadlines respected, so that recovery cannot revive expired or cancelled work.
18. As an operator, I want a precise blocker when identity is unavailable, so that another account or conversation never silently receives the request.
19. As an operator, I want a late acknowledgment to settle the original submission, so that a lost connection cannot cause a second assignment.
20. As an operator, I want to reconnect to retained output, so that I can follow a running turn without resubmitting it.
21. As an operator, I want cancellation to survive a restart, so that an older observation cannot undo a confirmed stop.
22. As an operator, I want revocation to affect only the exact owned turn, so that unrelated work continues during clock loss.
23. As an operator, I want the monitor to recover before Windows login, so that pending wakes run while I am away.
24. As an operator, I want recurring wakes to honor missed-run and overlap settings after downtime, so that recovery preserves my schedule.

## Implementation Decisions

- Operator-opened sessions self-enroll on the first verified turn even without
  a wake request. Prove a turn with no Wake tool call. Tool metadata alone
  only covers turns that invoke a tool. Do not require pre-prompt discovery.
- Wake-created sessions start with durable launch intent. Correlate the native
  conversation and client to that intent before enrollment. Record verified
  runtime configuration before sending the initial assignment. Distinguish
  creation, enrollment, accepted input and observed execution. Reconcile each
  uncertain transition before retrying. A launch ID cannot stand in for a thread.
- On resume, refresh verified attachment evidence for the same managed identity.
  Repeated observations converge. Honor suppression, enrollment policy and
  existing permissions. Enrollment grants no additional capabilities.
- Preserve ADR 0013. Agents act through their verified MCP connection. Host
  lifecycle observations cannot impersonate caller requests. Never accept
  caller-supplied host settings as proof.
- For eligible exact-self reopen-live requests, verify enrollment inline if
  necessary. Derive workspace, native store, account home, executable, endpoint,
  terminal session, socket and placement from host evidence. Preserve explicit
  profile restrictions. Existing operator bindings are conversation-wide.
  Automatic setup must not change another wake's destination or eligibility.
- Repeating registration after interruption must converge on the original intent.
  Surface missing evidence separately from monitor health. Keep exact live reuse
  available when restoration is blocked. Never substitute background delivery.
- Apply Plan 0264 and ADR 0012 to eligible recovery. Preserve account policy,
  harness, directory, original deadlines and occurrence identity. Recreate a
  missing server only at a declared socket. Revalidate current ownership before
  effects. Preserve unrelated tabs and report placement fallbacks and provenance.

## Testing Decisions

Test observable outcomes at three existing product boundaries. Use disposable
resources and an independent reader. Internal method calls cannot prove success.

1. Session lifecycle and managed inventory. Extend managed inventory and launch
   journal coverage with fresh, resumed and Wake-created sessions. Observe the
   first ordinary turn without a Wake call. Inject interruption after creation
   and after input acceptance. Verify one managed identity and one execution.
2. Public wake registration and inspection. Extend session-mode and recurring
   schedule coverage. Begin without a matching profile. Verify readiness and
   idempotency across process restart, including missing evidence, explicit
   suppression, conflicting accounts and another pending wake. Compare supported
   agent and operator readbacks.
3. Terminal and delivery observation. Extend live restoration and supervisor
   restart coverage. Verify one visible exact client and one correlated input
   after loss. Repeat observation, verify no replay and inspect unrelated tabs.
   Distinguish isolated restart evidence from an actual reboot receipt.

For the remaining cases, use the existing local session operations to submit,
read output, inspect results and cancel against a controllable recipient.
Delay replies, disconnect and revoke access. Compare what the caller sees with
the recipient’s recorded inputs and interrupts. For boot recovery, compare
the saved requests with monitor progress and independent completion markers
from the installed recipients. Preserve original deadlines in both cases.

## Recovery acceptance for #924 and #918

On December 21, GitHub confirmed #926–928 completed. Items 1 and 2 below
passed in disposable resources. Item 3 remains open. See RUNBOOK.md.

1. Resolve the intermittent acknowledgment, cancellation, stream and revocation
   failures recorded in RUNBOOK.md. Synchronize tests on observable events.
   Keep actual deadlines and safety checks intact, including under load.
2. Exercise the recovery paths above in disposable sessions. After an outage,
   respect missed-run and overlap policy. Recheck authority on recovery.
   Preserve cancellation and uncertain outcomes across restarts. Reconcile
   automatically and show the operator what remains blocked and why.
3. After separate authorization, reboot the Windows host with a pending
   one-shot wake and recurring schedule. Verify recovery before login without
   manual intervention. Observe each eligible assignment complete once with
   the packaged monitor and native clients. Use harmless synthetic tasks.
   Provider use requires separate authorization and a $5 qualification cap.

Keep both issues open until these outcomes are demonstrated. Use the existing
tests and runbook. A WSL restart alone cannot establish Windows boot recovery.

## Approved tickets

The operator approved the three testing boundaries and the following dependencies.
Local numbers identify the approved sequence. GitHub issues use text blocker references.

| Ticket | Outcome | Blocked by |
| --- | --- | --- |
| 01 (#919) | Enroll on the first verified operator turn | None |
| 02 (#920) | Enroll Wake-created sessions before assignment | None |
| 03 (#921) | Refresh identity on verified resume | None |
| 04 (#922) | Prepare recovery on a one-shot live request | 01 |
| 05 (#923) | Prepare recovery for recurring live schedules | 04 |
| 07 (#926) | Reconcile interrupted delivery and retain output | None |
| 08 (#927) | Preserve cancellation and revocation through failures | None |
| 09 (#928) | Recover pending wakes before Windows login | None |
| 06 (#924) | Verify terminal loss and unattended Windows reboot recovery | 03, 04, 05, 07, 08, 09 |

## Out of Scope

Account migration or credit routing (#791), new trigger types, policy bypass,
governor enrollment, automatic background fallback, changes to production
wakes, service installation, unapproved reboots and unapproved provider activity.

## Further Notes

The first-turn path depends on a verified prompt event and exact runtime
evidence. A failed observation leaves the prompt usable. Registration can
retry setup in the same turn. The existing one-shot selector remains available
for repairs. See RUNBOOK.md for the disposable acceptance environment and
limits of the evidence.
