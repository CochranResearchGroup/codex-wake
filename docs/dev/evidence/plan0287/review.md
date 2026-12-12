# P287 review

Frozen base b7b314cf; initial review eb4a8d7b, final qualified runtime39ff2ed4. Spec LOCAL-P287 and operator
correction: bindings first, recency absent binding; same-cwd order may be mixed.
Primary serial Standards/Spec review; no workers. Sources AGENTS, policies0005,
0006,0014,0016,0017, docs/agents/runtime-proof.md and Fowler smell baseline.
Diff git diff b7b314cf...eb4a8d7b, bounded to restore allocation and fixtures.

## Standards

No accepted hard-standard or consequential smell finding. New allocation owner
is used by both current-tab and batch recovery; existing catalog, native identity,
placement, pending-intent and capability seams remain responsible for effects.
No monitor hot-path change, native build/version gate, clock service or per-tab
background task. Explicit manual invocation does bounded metadata/roster reads.
App-owned/linked/SSH windows and non-shell native work retain input safeguards.
Private fixture tests and real stock journeys prove the user-facing call seam.

## Spec

R1 blocking accepted and fixed: old overlay discarded an exact confirmed binding
once observation became unknown, letting recency supersede intent after a gap.
Public regression red; eb4a8d7b retains last-confirmed ID. Live verified switches
and operator corrections keep precedence. No claim that unknown means live.

Three distinct recent sessions are allocated to three unbound views by current
index, even if only one view appears in the old pin. Current shells are eligible
while restore is foregrounded; root shell identity is inspected without relaxing
placement input guards. Missing saved windows consume remaining sessions; pool
shortage holds only extra slots. Known/pending IDs are reserved, inferred choices
are tagged current_cwd_recency, native launch intent captures selected ID before
input. Repeated live native selection retains exact attachments without shuffling.

Native red history retained: first journey lacked detailed failure capture;
second shows foreground invocation was excluded; third was an introduced predicate/
local-list name collision, corrected before deployment. Fourth passes6checks.
Final exact package qualification follows R1. Earlier affected first run includes
superseded conservative assertions; second included one nonexistent test-module
selection. These are retained distinctly from product failures and passing gates.

Accepted Standards0/Spec1 blocking resolved; no unresolved accepted blocker.

## Installed-preview findings

R2 blocking accepted: a missing saved view could consume a differently bound
current peer solely by position. Real private tmux/current correction regression
red demonstrates lost peer entry; matching now requires original geometry/name
or the same exact recorded ID. Positional fallback consumes unbound views only;
strongly bound peers remain their own entries. R2 regression green.

R3 accepted: an exact outstanding launch ID was vetoed by newer unassigned catalog
rows, reporting ambiguity instead of preserving the pending attempt. Public
journal-replay regression red/green retains that exact ID; execution still uses
existing pending-outcome guards. No launch retry/discard authorized by this fix.
Narrow adjudication only; final source/native qualification follows. No broad
second review. Initial installed fleet result retained, not relabeled clean.

R4 blocking accepted: filtering all authoritative saved records out of recency
planning also hid unbound current peers when the only pinned view was bound.
Public confirmed-view/two-current-view regression red/green; discovery now retains
scope templates from authoritative records while excluding them from reassignment.
Cloned new views drop original logical/assignment metadata. Exact binding remains
untouched and the free peer receives a distinct current session.

The older native pending helper failed before injected crash (exit assertion,
without child detail). Retain that result. Qualification fixture now pins the
explicit selected capable binary and captures unexpected child output. Its
store-only scenario clears only disposable fixture binding history, so it tests
absence of a binding under the operator's new binding-first policy. No production
journal changed. Requalify exact final package; don't relabel the failed run.

R5 blocking accepted: actual injected-crash journey reaches a retained owned native
client, but retry synthesizes its temporary staging window as another saved view,
making --title ambiguous. Observed exit2 at repeat after child exit-9. Recency now
excludes journaled staging/pending-cleanup views only with matching server epoch,
window/pane, PID and process birth. Owned client stays under the original pending
intent and existing placement reuses it; no journal discard or temporary-window
kill added. This also avoids treating displaced placeholders as fresh user tabs.
Native crash-retry journey is the regression; qualify exact updated package.

Batch stage journaling now adds the same PID/birth proof already used by invoking
restores before transfer. This is additive optional schema1 metadata; older
records remain on existing guarded reconciliation paths and gain no invented
ownership proof. Native pending test failed exit2 after its exact owned client
was launched; new proof lets allocation exclude that temporary view. No change
to final input/process checks or retrospective journal edits. Qualification pending.

Final dc072056 package:36 installed tests PASS46.760s; shared native6PASS40.970s
and crash-recovery native3PASS29.730s. Crash injected after launch, original client
PID retained through recovery, no duplicate window/client. All owned namespaces/
processes removed, provider turns0. R1-R5 resolved; no remaining accepted blocker.

R6 blocking accepted from installed pair preview: old unresolved im2 references
the conversation now independently running in im1. ID-only alias matching let
the old attempt consume/hide the current im1 entry. Public pending-record/current-
correction regression red/green. Pending choices now match only original server
and window generation, and cannot take a differently bound current view. Current
independent bindings remain visible even when they share that historical ID.
No old intent discarded or retried. Requalify exact narrowed matcher and verify
actual installed im1/im3 read-only selection before closeout.

R7 native regression accepted: a stock client without UUID title output was
recognized by existing restore binding checks but ignored by allocation, so a
historical pending ID could shadow its current view during --here selection.
The real native alias test red reaches select_current and returns old-pending.
Allocation now also reserves explicit resume UUID intent corroborated with native
metadata, live client birth, owner, home and exact endpoint. It is tagged
native_resume_intent, never client-ID output or a persisted confirmed observation.
Bare titles/CWD alone still do not establish identity. Client-emitted UUID output
keeps its stronger evidence. Requalify exact final package; no input guard relaxed.

R8 spec correction: old labels alone do not prove a missing window when the cwd
already has enough physical homes. R2's initial conservative interpretation could
recreate an old label alongside a differently bound peer. Revised public red/
green checks keep two existing homes as two views and preserve the peer's exact
ID; no new window solely for old-name mismatch. Historical slots may project onto
current homes while current recorded IDs win. Current names are selectable aliases
only when a qualified current attachment/destination exists. Pending older roles
still cannot consume unrelated current bindings (R6). Requalify final package.

R7 diagnostic resolved: app-server source was unavailable (SharedSourceError),
so the allocator saw no live attachment evidence at all. It had passed the
supported control symlink as an explicit endpoint; explicit readers reject links.
Resolve that known home-owned control alias before reading, as unbound selection
already does, then require reported home to match. Birth/UUID/endpoint diagnostic
receipts retained. Do not claim prior explicit-resume-only change fixed it.

R9 blocking accepted from actual pair preview: selected current index can collide
with an unselected old layout index. Batch code used (server, session, index) as
identity, returning extra outcomes (zip length error) and potentially widening a
selection. Fast public real-CLI regression reproduces exact zip error. Assignment,
mirror flags, requested destinations and selected-result filtering now carry full
canonical tab keys through planning, stripping transient tags before recovery.
Initial collision fixture required corrected account evidence; qualified fixture
then reproduced the exact product error and passes after fix. Temporary R7 debug
instrumentation removed; private diagnostic receipts retained. Final qualification
must cover current alias + collision + crash reuse, not just initial recency case.

## Final adjudication

Exact source39ff2ed4:39 installed tests PASS28.027s, native shared-cwd7PASS26.820s,
native injected-crash3PASS18.094s. All fixture-owned processes/namespaces removed,
provider turns0. Actual operator im1/im3 preview completed with2 distinct exact
current attachments and no effects. R1-R9 resolved. R8 supersedes initial R2
positional restriction: preserve current ID/name when projecting older slots.
R7 explicit-resume intent alone was insufficient; resolved control alias is also
required. No unresolved accepted blocker. Other native-inventory, uncertain prior
launch, SSH and application-ownership safeguards remain outside this bounded fix.
