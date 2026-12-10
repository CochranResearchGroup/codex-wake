# Stock Codex session-to-tab binding research

Work item: LOCAL-BINDING-RESEARCH-20261209 (related #826). Owner: primary.
Priority: high. State: DONE (research, not implementation). Dependencies: none.
WIP limit: one. Source review and synthetic runtime evidence complete; product
configuration/evidence-policy decisions accepted through grill-with-docs.

## Question and boundaries

Can stock Codex associate a conversation switch with its terminal efficiently,
including shared project directories/names? Compare daemon metadata, native TUI
identity output and transcript corroboration. Primary sources are the installed
immutable binary, its generated experimental protocol, official release source
and private native/tmux experiments. No production conversations, configuration,
monitor, native package or Wake implementation changed. Dirty main retained;
no linked checkout or commit was required for this research note.

Stop criterion: a cited capability matrix, observed transition cases, explicit
qualification gaps and recommended evidence rules. The initial12-call discovery budget was exceeded while settling the attachment
API, ID truncation and MCP read path; no exact per-source call counter was retained.
This is a research budget-tracking gap, not a runtime acceptance claim. No broad
session-history scan was performed. Four native
probe runs: baseline, socket-length setup failure, truncation-expectation failure,
and completed identity probe. First failures retained; no further runs needed.

## Findings

| Evidence | What it establishes | Limit |
| --- | --- | --- |
| Daemon thread metadata/events | Exact conversation IDs, status, fork parent, loaded inventory | Observed events do not identify the switching TTY, PID or pane |
| Current Wake matching | Unique conversation name = pane title, matching cwd, plus live client process birth | Inferred attachment; duplicate names/cwd remain ambiguous |
| Stock terminal title `session-id` | A TUI emits its displayed conversation identity into its pane title | 0.174.0 truncates to29ID characters plus `...`; must resolve uniquely |
| Stock status line `session-id` | Full displayed conversation ID in visible status line | Presentation can be hidden/clipped or stale; requires current client proof |
| `thread/attachment/*` | Persisted application-defined type/key/payload relationships | Native TUI connections did not populate these in the experiment |
| TUI MCP `read_thread` | Bounded structured history for an already chosen thread ID | Does not itself discover which terminal displays that ID |

### Stock identity surfaces provide a stronger path

The official0.174.0 status renderer maps `StatusLineItem::SessionId` directly to
`self.thread_id`; this is the **displayed conversation**, not an assumption that
the protocol's session-tree `sessionId` is the same identity. Terminal-title
`SessionId` uses that value but truncates it to32characters, reserving3 for
`...`. A UUID is36characters: use the29-character prefix only to find a unique
full ID in the selected daemon/home, then verify the full metadata. Never store
the truncated value as a conversation ID. The visible status line exposes the
full ID. [Status renderer][S1], [thread/session/fork fields][S2].

The private successful configuration was:

```toml
[tui]
terminal_title = ["session-id"]
status_line = ["session-id"]
```

These are source/runtime findings, not a configuration rollout. A readable
Byobu window name and a pane's OSC title are distinct attributes. Any rollout
must preserve operator window names, existing title preferences and formatting.
The probe observed pane titles, not a separate window-name assertion.

### Native attachments are not automatic TUI attachment attestations

The API accepts caller-supplied attachment type, identity key and JSON payload;
notifications describe persisted creation/deletion. Reverse lookup returns
threads owning that supplied identity. Both original probe threads had zero
attachments while real TUI clients were attached. This could store a future
Wake association, but writing one would record Wake's claim, not independently
prove the client switched. [Attachment protocol][S3].

`initialize` client information contains name/title/version, not a TTY or pane.
The inspected public thread fields and observed daemon notifications did not
provide an exact external client-to-pane transition. This is the inspected
release's capability boundary, not proof that no future upstream interface can
provide it. [Initialize contract][S4], [thread contract][S2].

### Current Wake matching is inferred

`build_snapshot` matches canonical pane title against conversation name and
requires cwd equality plus one identified Codex client. It marks the result
`metadata_matched`; multiple candidates are ambiguous. `TabTraits._session`
subsequently checks pane/PID/start identity against that inferred attachment.
This process check prevents recycled-process claims but cannot detect a thread
switch inside the same process by itself. [Wake matcher][W1], [trait guard][W2].

### Transcript comparison is corroboration, not identity

TUI MCP `read_thread` reads metadata and bounded turn/item pages for an explicit
thread ID. It doesn't return a terminal mapping. The synthetic threads were
seeded with the same user text: content equality cannot distinguish them.
Rendered tmux output additionally contains banners, composer drafts and status
text. The baseline capture even showed `/new` or `/fork` still in the composer
at fixed sample times; command text is not proof of completed switching.

Prefer extracting the dedicated status identity over fuzzy answer-tail
matching. Structured-history comparison can help investigate an ambiguous
candidate, but should not establish a live binding by itself. MCP behavior here
is source-traced; the callable production TUI MCP was deliberately not used to
read unrelated production conversations or masquerade as a fixture connection.
[Native MCP implementation][S5].

## Private runtime experiment

Installed `codex-cli0.174.0`, Linux tmux3.4, immutable native binary SHA256
`3ad531ae35b6619a9a6545d8d337aefb6efe9a63c7595da813a2c1e837944c1f`.
Official tag `rust-v0.174.0` resolves to
`2d42293d1d32079068f1e4ed8aa70fdbf146ec01`; fetched from OpenAI origin without
checking out or modifying its existing source working tree. Generated protocol
came from the exact installed binary. Browser source retrieval failed; source
claims above were verified from the fetched Git objects, not browser snippets.

Two stock native clients shared one directory. One switched through these
cases, with a persistent passive daemon observer and targeted metadata reads:

| Case | Observed result |
| --- | --- |
| Initial independent clients | Each title prefix resolved uniquely; full status IDs agreed |
| `/new` | New conversation ID, same pane/PID/process start identity |
| `/resume OTHER_ID` | Exact requested ID, same process; other pane still displayed it too |
| `/fork` | New displayed ID; native `forkedFromId` identified the source |
| Duplicate conversation names | ID-based matching remained unique |
| Exit/relaunch via private respawn | Original requested ID returned; process identity changed |
| Observer reconnect | Loaded-thread listing available again; terminal identity remained readable |

All snapshots passed unique-prefix resolution and full-status-ID agreement.
The first five cases retained one client PID/start identity. Resuming another
pane's conversation also demonstrates that the live relationship can be
many-to-many: one conversation may legitimately have multiple visible clients.
Preserve observed attachments; don't mistake this for authority to create extra
restore clients. Recovery must distinguish intended saved mirrors from an
accidental duplicate launch.

The passive observer received15notifications totaling4,538bytes, including
2thread-start events; no notification supplied a terminal/client address.
Both seed threads' application-defined attachment lists stayed empty.
No provider requests occurred. Daemon/TUI/private tmux teardown completed;
post-run process inspection found zero fixture Codex processes.

Bounds and limitations:

- Fixed-time baseline captures are exploratory, not accepted switch assertions.
- First ID probe failed due AF_UNIX path length; next failed because the probe
  expected32literal ID characters instead of29plusellipsis. Corrected final
  probe used bounded predicate waits and passed all transitions.
- Reconnect listing was tested; a switch specifically during the disconnected
  interval was not. No event replay/completeness guarantee is claimed.
- No CPU/soak profile or production-scale resource measurement. Event byte
  counts demonstrate a small synthetic event sample, not a fleet cost guarantee.
- No Windows, SSH relay, child-agent navigation or pane-move acceptance here.
- No attempt to spoof OSC titles; this is client-output evidence corroborated
  with process and daemon identity, not a cryptographic daemon attestation.

Private scripts, first failures, generated schema, full synthetic snapshots and
`summary.json` remain under user-state qualification/session-tab-binding-20261209.
No raw production transcript was read or added to Git.

## Recommended design frontier

1. Integrate the session catalog internally, exposed consistently through the
   CLI/API/MCP operation tree; no codex-recent executable dependency.
2. Record Wake launches, then verify the actual displayed ID. Continue tracking
   later `/new`, `/resume` and `/fork` transitions using the current client signal.
3. Prefer the stock ID-bearing title plus unique exact metadata resolution;
   optionally corroborate the full ID status line. Preserve readable window names.
4. Retain one daemon event connection per endpoint. Treat events as invalidations,
   refresh affected identities, and use bounded terminal reconciliation on
   reconnect or missing events. A switch like `/resume` needn't create a thread.
5. Persist append-only per-tab transitions with namespace, full conversation ID,
   process birth and evidence type. Expire live confidence when the process exits.
6. Retain all legitimate live views. Make restore idempotence about reproducing
   the intended saved attachments, rather than imposing one global tab per ID.
7. Reject prefix collisions and unresolved identity. Titles/cwd/recency/history
   and transcript similarity help rank candidates but do not independently prove
   an exact live attachment.

## Design decisions accepted after research

Operator response: "yes all" to round1.

- Cover registered Codex homes, including stock clients launched outside Wake,
  using the native identity signal while preserving readable Byobu window names
  and existing display preferences.
- Transcript similarity may suggest candidates; automatic recovery requires
  stronger binding evidence. Matching answer text alone never establishes ownership.
- Preserve intentionally saved multiple terminal views of one conversation.
  Repeated restore must not add accidental clients beyond those saved views.
- Standing requirement: integrate session-catalog code/logic internally, expose
  first-class CLI/API/MCP operations and share it with restore. No external
  codex-recent executable dependency in the intended implementation.

Operator response: "ye sall" (yes all) to round2.

- Add `session-id` to existing title items without replacing/reordering existing
  items; preserve readable Byobu window names. Avoid duplicate identity items.
- Leave running clients untouched. Identity reporting activates on their next
  normal start; expose weaker confidence until adequate evidence is available.
  No automatic restart, injected slash command or foreground interruption.
- Provide explicit tab-to-conversation binding correction across CLI/API/MCP,
  with candidate preview and a durable attributable correction record. A manual
  correction must remain distinguishable from directly observed live identity.

Design frontier exhausted for this bounded native catalog/binding correction.
Accepted scope includes internal catalog integration, native identity observations,
recorded launch/transition evidence, intended mirror restoration, safe rollout
and operator correction. Existing SSH discovery remains related broader scope;
this research does not qualify remote identity transport. Implementation should
be specified and ticketed against these decisions and the source/runtime limits
above. No production configuration change or implementation has been made.

Memory disposition: unavailable. Local atlas discovery failed with ConnectTimeout;
no configured Graphiti MCP tool is present. Source-based research continued;
no Graphiti write attempted. Receipt retained with private qualification evidence.

[S1]: https://github.com/openai/codex/blob/2d42293d1d32079068f1e4ed8aa70fdbf146ec01/codex-rs/tui/src/chatwidget/status_surfaces.rs#L837
[S2]: https://github.com/openai/codex/blob/2d42293d1d32079068f1e4ed8aa70fdbf146ec01/codex-rs/app-server-protocol/src/protocol/v2/thread_data.rs#L205
[S3]: https://github.com/openai/codex/blob/2d42293d1d32079068f1e4ed8aa70fdbf146ec01/codex-rs/app-server-protocol/src/protocol/v2/thread_attachment.rs#L1
[S4]: https://github.com/openai/codex/blob/2d42293d1d32079068f1e4ed8aa70fdbf146ec01/codex-rs/app-server-protocol/src/protocol/v1.rs#L29
[S5]: https://github.com/openai/codex/blob/2d42293d1d32079068f1e4ed8aa70fdbf146ec01/codex-rs/tui/src/dynamic_tools.rs#L395
[W1]: https://github.com/CochranResearchGroup/codex-wake/blob/463fb0865186c96c661d5c22b8d7a32d63de1976/src/codex_wake/sessions.py#L56
[W2]: https://github.com/CochranResearchGroup/codex-wake/blob/463fb0865186c96c661d5c22b8d7a32d63de1976/src/codex_wake/tab_traits.py#L424


## Specification and ticket publication

Operator approved the public installed-native operation seam and seven vertical
slices. Canonical spec: https://github.com/CochranResearchGroup/codex-wake/issues/837.
Children #838–#844 have ready-for-agent labels, native sub-issue relationships
and the approved native blockers. #838 and #839 can start independently.
Execution status: docs/dev/plans/0277-2026-12-09-native-session-catalog-bindings.md.
Research/design/publication are complete; implementation remains unstarted.
Existing #826 is unchanged. The code still has the external codex-recent
integration pending the catalog ticket; this note does not claim otherwise.
