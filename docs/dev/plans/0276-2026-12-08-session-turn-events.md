# P276 | Session turn events starting with stock Codex

State: OPEN
Owner: primary / operator design interview
Scope: specification and terminology only; no implementation or live configuration changes.

## Current State

Rounds 1 through 6 accepted by the operator. Further interview required before specification completion. Existing unrelated dirty checkout changes preserved; additions to GLOSSARY.md append only.

## Accepted decisions

1. Turn-ended observations distinguish completed, failed and interrupted outcomes. Task completion is a separate explicit declaration; a final assistant message does not close a task.
2. Wake durably records accepted events, updates session observations, and immediately reconsiders queued messages and event-dependent wakes. Delivery checks newer turn activity and DND; an older completion event cannot override newer busy status or DND.
3. Enabling Wake integration configures supported event reporting automatically for enrolled stock and modified Codex profiles, preserves existing callbacks, and exposes reporting health. Sources feed a common event model while declaring their capabilities.

4. Reporting retains events locally through Wake outages and retries until durable acknowledgment, without preventing Codex from finishing. Retransmissions are deduplicated; reporting failures remain visible.
5. A disappearing session without a terminal event produces a lost-session observation and unknown turn outcome. Recovery reconciles available session history; process exit or silence never establishes successful completion.
6. Authorized callers can create durable one-shot or recurring subscriptions targeting sessions or tasks, including across Wake peers. A subscription authorizes its specified notification, not additional interruption, DND override or resurrection rights.

7. Registration records a precise boundary: follow the active turn when present, otherwise the next turn; reconcile races so completion during registration is not missed. Explicit turn selection is also supported.
8. Default subscriptions notify on completed, failed and interrupted outcomes; session disappearance reports unknown separately. Success-only filters are permitted, while failures remain visible in subscription status.
9. Notification payloads include session/tab identity, turn ID, outcome, cwd, a bounded final-answer excerpt when available, and an authorized full-record reference. They omit full transcripts and preserve originating identity/reference across peers.

10. Multiple sources provide evidence about one originating session/turn, not separate completions. Deduplicate by originating identity, retaining provenance; observations lacking sufficient identity are reconciled before triggering subscriptions.
11. Late observations update the affected turn and may resolve an unknown outcome without overriding newer activity. Subscribers previously notified of unknown receive an identified correction; already-delivered completion notifications are not repeated.
12. Preserve existing callbacks through a managed dispatcher with independently invoked handlers. Track Wake-owned configuration and detect user edits without overwriting conflicts. Select reporting mechanisms by capability and expose degraded reporting.

13. The session-owning Wake peer retains originating events; the subscriber peer retains subscriptions and delivery progress. Reconnection resumes from recorded progress. Hub access does not become a prerequisite for local operation.
14. Retain metadata, outcomes and bounded final-answer excerpts with configurable retention; full transcripts remain in existing history. Storage limits never silently discard unacknowledged events or pending notifications: expose backlog and reporting gaps.
15. Session subscriptions follow logical conversations across tab moves, renames and restoration, recording harness/process incarnations separately. Unrelated conversations reusing tabs do not inherit subscriptions. Exact-turn subscriptions remain pinned to that turn.

16. Task completion is declared through an explicit Wake operation identifying task, outcome, summary and evidence references, available through CLI/MCP for stock Codex and a convenient Wake Codex slash command. Declaration does not replace required acceptance or ticket closure.
17. CLI, MCP and central API expose reporting health, event reads, subscription create/list/pause/resume/cancel and delivery receipts. Natural-language requests resolve through these operations.
18. Disabling reporting stops new collection, preserves retained history/pending deliveries, and marks affected subscriptions reporting unavailable. Restore previous callbacks only while Wake still owns configuration. Re-enabling reconciles available history and exposes unrecoverable gaps.

## Evidence and limits

Upstream documentation examined in preceding research: https://learn.chatgpt.com/docs/config-file/config-advanced#notifications documents notify / agent-turn-complete. https://learn.chatgpt.com/docs/hooks documents Stop and continuation behavior. https://learn.chatgpt.com/docs/app-server documents native turn events. Source support and installed-version compatibility require qualification; documentation is not runtime proof. Current-main local_session_events.py consumes turn/completed for observed sessions; universal reporting by arbitrary stock sessions is not established. Stop is a continuation decision point and cannot simply be treated as final completion.

## Open design frontier

Delivery acknowledgment semantics; contradictory source evidence; pause/cancel boundaries. Later branches include numerical retention defaults, backlog limits, operational diagnosis, platform coverage and acceptance.

## Non-goals

No live profile edits, service restart, callback installation, message dispatch, release or deployment during the interview. No task closure inferred from a turn boundary.

## Acceptance and definition of done

Record operator decisions and canonical terminology as each frontier settles. Complete the interview with no silently assumed design branches, then obtain confirmation of shared understanding before implementation. A later implementation packet must prove stock/modified behavior, outage recovery and absence of duplicate delivery through public installed surfaces.

## Work tracks

Primary owns the serialized interview and terminology. No workers required for this documentation round; source qualification may be delegated if an unresolved fact blocks a later question. Memory disposition: forbidden; no explicit memory-update request.
