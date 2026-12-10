# P277 release review

User explicitly authorized PR review, merge and deployment after source delivery.
Reuse original broad review and qualified unchanged owners. Reconcile current-main
carry by intent; do not drop deployed847/849 schedule corrections. Runtime carry
is wake_live_restore and recurring_schedules, each with targeted validation.

## Standards

Closed-world catalog-index review at e9f0a560..72aa93bb: no blockers or critical
regressions. Read-only two-part timestamp query stays in the shared catalog owner,
uses a validated existing nonpartial native index, and retains cancellation/limits.

## Spec

No blockers in reviewed catalog delta: millisecond precedence, nullable fallback,
full-ID tie order, scope/revision cursors and filters retained. One readonly SQL
snapshot keeps partition reads coherent. Real-store inspection now succeeds; no
private rows or history are published. New issue851 owns this release correction.

## Acceptance fixture disposition

Initial native attempts failed at distinct phases. One directly captured partial
probe_deadline setup despite3native clients. Original two mirror-phase capture
states were not retained, so no individual root cause is invented. A controlled
readiness-only probe and maintained public-interface barriers establish complete
current identity/placement before capture; all original17post-effect checks pass.
No production timeout or resource gate was relaxed. First failures remain retained.

## Deployment boundary

Package activation remains separate from source/isolated acceptance. Existing
identity-config previews are held by old registered-home generations; preserve
those guards and do not silently rebind registries or modify profile settings.
No native Codex executable update, client restart or live batch restore is needed.
Final deployment receipt must prove selected prefix, source/wheel parity, relevant
Wake service identities, application health, rollback custody and client continuity.
