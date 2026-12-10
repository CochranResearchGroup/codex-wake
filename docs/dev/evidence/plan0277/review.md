# P277 final review | one invocation

Frozen base4b9408a924ce879e758b6ac049696897644bc91c; head7d00500ce6b0f4dc810522a4be388c72b10a4fa7. Independent read-only Standards and Spec reviewers; no reviewer tests or effects. Primary verified every accepted source path.

## Standards

R1 blocking/high: configuration rebuild closes feeds without withdrawing binding confidence or clearing cached per-session snapshots. Removed workspaces can survive in merged confirmed output. Verified TabObserver.tick configuration branch calls _close_feeds, which bypasses BindingObserver.unavailable. Runtime-proof rule: record unknown outcomes and reconcile before retries. Remedy: explicitly invalidate scopes on owner replacement, then qualify replacement inventory.

R4 nonblocking_backlog/low: duplicated socket credential/process-birth/generation qualification in session_binding_cli and session_launches is a possible Duplicated Code smell. Architecture policy prefers concentrated knowledge. Canonical generation is now aligned and qualified; consolidate a shared scope owner in a later bounded change, not this corrective pass.

## Spec

R2 blocking/high: restore_binding_evidence._same rejects a latest binding after moving the same exact window/pane to another terminal session. Requirement: tab renames/moves preserve binding history; confirmed post-pin observation must precede stale pin. Remedy: separate exact physical attachment continuity from location, preserve placement safeguards.

R3 blocking/high: restore_assignment counts intentional mirrors inside each session group; two saved views in different sessions never acquire per-attachment matching. Requirement: preserve intentionally saved multiple views, deduplicate retry per intended attachment. Remedy: count saved views over the full selected server layout, retain per-session placement.

One bounded post-review TDD pass begins after adjudication: reproduce R1,R2,R3 at existing observation/restore seams, then fix and qualify. No second broad review planned.

Summary: Standards1blocking high plus1nonblocking smell; Spec2blocking high.

## Bounded remediation outcome

R1 resolved by8a4f6746: replacing/closing retained owners withdraws every affected
scope and clears staged snapshots. Native registered-workspace deletion red
retained; final native observer PASS10.932s at4d45c5ba.

R2 resolved bybed66b30,dc38086a,4d45c5ba: exact physical continuity is independent
of session name; retained observations preserve actual location fields. Qualified
completed placements link replacement panes and follow later placement chains,
with generation pins and retained immutable prior completion records. A critical
later-switch regression and a repeated-placement-chain failure were reproduced
and repaired within the same pass.

R3 resolved byf9bcaf3f: count intended views before session/selector filtering,
then allocate independently inside each session. Existing invoking-tab selection
retains the same intent. Installed native16-check journey PASS63.700s covers
cross-session survivor/missing view, selected-session-only recovery, stable retry
and moved-tab current identity. Focused31checks PASS9.135s.

R4 remains a nonblocking source-refactor backlog item owned by the coordinator;
no behavioral failure remains from the original generation mismatch. No second
broad review or second post-review remediation pass ran. Comprehensive final
source suite remains a separate running qualification gate.

Summary: Standards1high blocker resolved and1nonblocking smell retained;
Spec2high blockers resolved.
