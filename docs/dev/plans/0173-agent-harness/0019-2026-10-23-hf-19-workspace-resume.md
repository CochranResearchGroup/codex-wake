# HF-19: Restore a saved workspace and its conversation bindings

State: TRIAGE
Owner: ecochran76; implementation assignee unassigned
Work item: CW-HARNESS-173/HF-19 (local draft; not posted)
Priority: P1
Area: Workspace organization
Blocked by: HF-17, HF-18
Grill state: TRIAGE; read prerequisite decisions before freezing design
Implementation state: NOT_AUTHORIZED; own grill-with-docs and approved handoff required
Source baseline: 7ef73b12dde59cedbd98b5b73ac5250106ee63aa / v0.20.0
Parent: [Plan0173](../0173-2026-10-23-agent-harness-backlog.md)

## Outcome

Reconcile a Byobu-restored or newly recreated layout with saved agent bindings, including the holding workspace.

## Repository surface and reuse

HF-16/17 layout state; HF-18 agent resume; Byobu restore integration; logical window inventory.
Extend existing runtime, durable-state and authority mechanisms; do not infer that an existing capability must be rewritten.

## Grill-with-docs gate

Start with Matt’s grill-with-docs: read AGENTS.md, GLOSSARY.md, relevant ADRs/docs and current code/tests. Retrieve factual answers from the repository; ask the operator product/tradeoff questions. Return resolved design, required glossary/docs changes, evidence and a bounded implementation handoff before coding. Use Previews for more than a few questions. Completion of a prerequisite does not waive this ticket’s own interview. Missing native capability stays unsupported/unqualified.

### Confirmed recovery behavior

Wake continuously records the Byobu environment, including manually started
conversations and tabs without scheduled wakes. The first release restores on
operator request. Provide a read-only inventory and selection of all tabs, an
individual title, or saved tab numbers and ranges in a chosen terminal session.
Earlier saved states are selectable. Preserve newer work when recovering an
earlier state. Exact command spelling remains a design choice.

For direct SSH, the source owns tab placement and the destination owns the
harness and conversation. Discover their binding while the view is live. When
the view leads into an existing Wake-managed remote tmux or psmux session,
remember its full layout once and the window each source view presented.
Prefer direct SSH for new views. A manual tab restore can reattach to a
surviving nested session. Recreating a lost nested multiplexer requires a
separate explicit operator choice, including during a restore of all tabs.

A partial restore keeps its selected saved state while the operator restores
the set in stages. The inventory shows both the selected state and current
tabs. With five of forty restored and two newer tabs open, restoring the full
set recovers the remaining thirty-five and preserves all seven open tabs.

Keep the selected state and recovery progress across a second reboot. An
observed deliberate close removes that tab from subsequent bulk restores of
this set. The operator can still request it explicitly. Loss of observation
alone leaves the saved tab eligible. Require positive evidence of an intentional
close. Pane disappearance, SSH disconnection and terminal server exit are
insufficient. Restoration remains manual.

Share unchanged bindings across historical states. A one-tab rename records
the change while both complete layouts remain reconstructable. Retain the
state selected for an unfinished restore until completion or explicit abandonment.

Wake maintains an up-to-date roster linking terminal sessions, tabs and panes
to their harnesses and exact conversations where observable, including SSH
views. Continuous tracking must have low overhead with dozens of idle tabs.

Reuse the existing tab observations and update affected bindings on change.
Keep the last verified binding and observation time when a destination becomes
unreachable. Label it stale, reconcile on return or explicit refresh, and
verify a selected binding before taking a restore action. Share remote
observations and outage retries across views of the same destination within
the same account and execution scope.

Low overhead is a release requirement. Measure the existing monitor baseline
and set numerical budgets before acceptance. Compare tracking enabled and
disabled with 50 idle tabs, including multiple SSH views of one host. Measure
CPU, memory, disk writes and remote requests at idle, during a burst of tab
changes and during a host outage. Verify zero recurring per-tab idle writes
or probes and one shared retry schedule per unreachable destination scope.

A manually reopened attachment satisfies its saved entry when Wake verifies the
exact conversation in its original execution scope. Preserve its current
placement and any occupant of the saved slot. Report both placements. A title
or working directory match alone is insufficient.

Track each saved SSH view separately from the remote session it presents.
Reusing one manually restored view satisfies only its saved entry. Restore
other missing views against the same surviving remote session, each at its
saved window.

On Cooper, support the operator's SSH → byobu-restore → Wake restore workflow.
Inside Byobu, an unqualified selection uses the containing terminal session.
From a native shell or plain SSH shell outside Byobu, use the local host's
shared recovery target where configured. On Cooper, resolve that target using
the same precedence as byobu-restore: BYOBU_RESTORE_SESSION, the shared-session
record under the configured state directory, then default. An explicit session
selector takes precedence. Show the resolved host, session and selected Wake
state in the read-only listing. Applying a selection preserves caller focus.

Reconcile saved conversations with the actual panes of the recovered layout.
A recreated shell is a placement candidate; verify what is running before
resuming a harness. Keep top-level layout recovery and Wake binding history
distinct, including when Byobu used its previous-boot fallback.

The read-only inventory covers the selected tmux server, grouped by terminal
session. Mark the current session and include tracked sessions now missing.
Include app-created sessions such as those owned by codex-bots. The shared
recovery target sets the default for unqualified tab selectors outside Byobu;
it does not limit inventory or bulk restore. Restore-all reconciles tracked
sessions on this server and preserves session boundaries and caller focus.

Reuse an app-created session the owner has already recovered. If it is
missing, use the owner's supported recovery path where available. Distinguish
verified app recovery from recovered terminal layout. A matching tmux session
name alone does not verify bot state.

## Acceptance evidence

- [ ] With the operator attached to the shared session, include a separate
  app-owned session in inventory and bulk restore. Verify that an already
  recovered app session is reused and the operator retains focus. Report
  layout and app state separately when only the layout can be verified.


- [ ] After a disposable Byobu layout restore, run Wake from inside the
  recovered session and from an outside SSH shell using the same shared target.
  Both select the intended layout, reuse live conversations, restore missing
  bindings once and preserve the caller's attachment and focus.


- [ ] Save two local SSH tabs viewing different windows of one remote tmux
  session. Manually reconnect one, then restore all. Verify exactly one new
  local view, both intended windows, and the same surviving remote session.

- [ ] With the saved conversation from tab 7 manually resumed in tab 12 and
  unrelated work in tab 7, bulk restore reports both placements, launches zero
  additional clients for that entry, and leaves both tabs in place.

- [ ] One preview maps restored tabs to known agents without relying on old tab numbers or reused tmux IDs.
- [ ] A partial restore reports each agent as launched, conversation-resumed, ready or blocked.
- [ ] Conflicting existing tabs and missing profiles are preserved for operator decisions.

## Scope limits and integration

No duplicate agent launch, implicit work replay, all-host desktop restoration or account auto-switching.

This draft grants no live provider input, production/account/service change or manipulation of existing operator tabs. Begin with provider-free evidence at the real caller seam; record any later canary authority separately. Preserve exact identity/grants, original intent/deadline and uncertain-effect reconciliation. Shared CLI/MCP/schema/profile edits retain one integration owner; see the parent collision map.
