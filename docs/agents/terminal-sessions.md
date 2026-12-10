# Named terminal sessions

A terminal session contains tabs; a tab contains panes and running processes.
Agent conversations have their own identity. A saved session may be empty without
keeping a native container or agent alive. Listing discovers native sessions before
adoption; editing adopts their settings without restarting existing work.

Use the installed command's help and [generated reference](command-reference.md)
for exact fields:

```sh
codex-wake tabs sessions list
codex-wake tabs sessions list --json
codex-wake tabs sessions create --name bots
codex-wake tabs sessions show --session bots --json
codex-wake tabs sessions open --session bots
codex-wake tabs sessions update --session bots --changes '{"name":"workers","description":"Batch work","labels":["automation"]}'
codex-wake tabs show --session workers --json
```

Names are scoped to a server. Add `--server SERVER` when needed.
Use `SERVER::NAME` in `--session` or `--destination`, and
`--tab SERVER::NAME:@N`, to qualify a name with the exact SERVER column value. Ordinary tab
commands accept `--session NAME`; omission selects the current tmux context when
unambiguous. Interactive terminals can choose among candidates; noninteractive
commands return structured candidates without waiting for input. Stable saved IDs
survive rename. Deleting and reusing a name creates a different identity.

Launch defaults use `--changes '{"defaults":{"cwd":"/absolute/path","argv":["/bin/sleep","60"]}}'`.
They apply to new launches, never existing tabs. A configured launch profile is a
separate authenticated launch choice; editing defaults grants no provider access.
Native Windows cwd defaults accept Windows absolute directories and are checked on Windows.
Custom argv and selected-profile defaults are explicitly refused before being saved;
launching them remains unsupported without a qualified
launcher; no shell substitution is used. The separate codex-bots launcher owns its
named session reuse and must not restart or duplicate existing bots on reuse.

## Inspect the saved environment after reboot

After connecting to Cooper and running `~/bin/byobu-restore`, run
`codex-wake restore` to list the saved tabs. The listing groups them by
terminal session, including sessions created by other applications on the
same tmux server. It reports the saved layout and marks the containing
session. Use `codex-wake restore --json` for pane and conversation details.
From an SSH shell outside Byobu, the default session follows the helper's
shared-session setting. Inside Byobu, it follows the containing session.

For example, preview saved tabs 1 through 25 and 29 through 40, or restore
three entries in another terminal session. A number always denotes its saved
position. A repeated command reports verified clients already attached.

```sh
codex-wake restore --dry-run '1-25,29-40'
codex-wake restore --session workers '1,2,7'
codex-wake restore --all
```

The existing tab monitor records changes as it observes them. Check it with
`codex-wake tabs monitor-status`. On a new installation,
`codex-wake tabs monitor-start` starts tracking, and
`codex-wake tabs startup enable` enables the same monitor at login on Linux.
A conversation can be tracked without scheduling a wake. A last-known entry
retains its saved location when the monitor loses contact.

## Preview, apply and undo

```sh
codex-wake tabs relocate preview --destination workers --tab default:@3 --json
codex-wake tabs relocate preview --destination workers --filter harness=codex --pattern repository='*/project' --json
codex-wake tabs relocate preview --destination workers --group batch --json
codex-wake tabs relocate preview --destination workers --label automation --json
codex-wake tabs relocate apply --plan-id PLAN --json
codex-wake tabs relocate status --plan-id PLAN --json
codex-wake tabs relocate undo --receipt-id RECEIPT --json
```

Preview freezes exact tab/process identities, destination identity and category
revision. Apply rechecks them, preserving panes/processes and focus by default.
A group or label selects a category; saving it alone does not move tabs. Advanced
`--selection` JSON supports `all`, `any`, `not`, exact/pattern predicates and
explicit `{"field":"harness","unknown":true}`. Unknown or stale traits do not
match ordinary comparisons, including negated comparisons.

Inspect every per-tab outcome: batches can be partial, held or uncertain. Reconcile
with status before another intent; reuse the retained plan instead of blindly
replaying a missing response. Undo restores only tabs still in the resulting
placement; later manual moves are skipped. Successful manual movement and undo
hold automatic routing until explicitly resumed.

## Routing and deletion

Save a rule with `tabs routing save --name NAME --destination SESSION --selection
JSON`, optionally setting priority and stability seconds. Enable it explicitly
with `tabs routing enable --rule-id ID`; by default all tabs already present are
excluded, even if their traits change later. Add `--include-existing` only when existing
matches should participate. The owned monitor starts for continuous routing.
Rules require stable observations; conflicting equal-priority destinations hold
rather than choose arbitrarily. `tabs routing status --json` exposes decisions.
`tabs routing pin`, `unpin`, `hold` and `resume` take an explicit `--selection`.
Resume releases a hold; it does not remove a pin. Holds survive process restart.

```sh
codex-wake tabs sessions delete --session empty-name --json
codex-wake tabs sessions delete --session old --destination workers --json
codex-wake tabs sessions delete --session old --terminate --json
```

Populated deletion requires an explicit drain destination or termination. A partial
operation retains the session and its outcomes. Confirmed deletion disables rules
targeting that saved identity; name reuse does not reactivate them. Retain the
plan ID to reconcile uncertain deletion.

## Stable tab identities

Reorder plans and transfer receipts retain original observations, but changing a
pane title, foreground-command hint or current directory alone does not replace a
tab. Namespace, window/pane roster and process births remain fenced. Ordering
also checks focus, pins, bindings, repository and the chosen activity/trait facts;
a relevant change still requires a new preview. Undo preserves later manual moves.

For direct tab lifecycle and ordering API/MCP mutations, use the resource's `lifecycle_target`
from `tabs.list`/`tabs.show`. It remains valid across those incidental pane metadata
updates. The ordinary `target` stays strict for input/capture. Local CLI resolves
the appropriate pin automatically. Fresh legacy lifecycle targets remain accepted;
retained version-one plans and receipts are read without rewriting their history.
Moves use the destination resource's `lifecycle_target` for `expected_destination`
as well as the source resource's `lifecycle_target` for `expected_target` and the
request target. A fresh strict discovery target is also accepted on either side,
but cannot survive a display change; refresh it or use the stable lifecycle pin.

## Transport and qualification boundaries

WSL-hosted tmux/Byobu supports same-server whole-tab relocation. Native psmux
session CRUD is qualified separately; cross-session moves between psmux servers
remain unsupported and are rejected before effect. Cross-host migration and
Windows-native service hosting are outside this workflow.

CLI, stdio MCP, authenticated HTTP API and OAuth MCP share the operation contract.
Remote mutations must use a fresh `expected_target` and `_request` envelope;
session/routing/relocation operations use the `@terminal-sessions` management
target, with grants scoped to its stable fields. Generation changes fence stale
intents. Existing resource grants do not become session-management grants.
Native PowerShell uses the portable controller client against that same authority.

Source tests, immutable installed-package acceptance and deployment are separate.
The #534 receipt records the exact wheel, private Linux/Windows prefixes, transport
calls and cleanup. It does not install or activate this version in production.
Existing long-lived clients need a deliberate reload only after a future approved
deployment; no reload is required merely because source tests passed.

## Interrupted or partial recovery

After reconnecting, run your usual Byobu layout restore, then run
`codex-wake restore` to see the saved conversations. Restoring a subset pins
that saved layout. You can open other windows and reboot again while finishing
the same recovery. The inventory also shows the latest observed layout when
the two differ.

The pin retains layout, not an obsolete conversation choice. Default recovery
uses `codex-recent --json --here -n 128` on PATH with the selected `CODEX_HOME`
and project directory. It consumes the utility's usage ordering and compares
recorded bindings for each tab. Several tabs can share a project: each must have
its own lineage or independently qualified session-name match. A newer session
without a defensible tab assignment holds recovery rather than falling back to
an older session. A genuinely single-tab project can use its newest session.
Fresh terminal discovery includes peers opened since the last monitor snapshot.

The utility is read-only, bounded to three seconds per home/project and called
once per distinct home/project per manual command. Historical binding reads are
bounded to10,000 records; pending recovery reads to1,024 receipts. No periodic
store scan or provider call is added. Missing utility, unavailable metadata and
ambiguous assignments produce held outcomes. JSON includes selection evidence
and bounded candidate IDs. An interrupted launch retains its chosen session in
the existing recovery journal so retries reuse that same client.

`--state STATE_ID` (including `--state latest`) explicitly requests that exact
historical snapshot and bypasses this current-store selection. Busy clients and
shell drafts remain protected; exit an obsolete client before restoring its tab.

The listing reports unavailable workspaces and their observation failure reasons.
JSON includes `observation_status` and `unavailable`. A fresh snapshot can contain
partial observations when a workspace probe reaches its deadline.

```sh
codex-wake restore --session default
codex-wake restore --session default 1-5
codex-wake restore --all --preview
codex-wake restore --all
```

A verified deliberate close is skipped during bulk recovery. To request that
tab again, list saved layouts with `codex-wake restore --history`, then select
its original tab, for example `codex-wake restore --state "$state" --session default 4`.
Use `codex-wake restore --abandon` to release an unfinished recovery. You can
still select the saved layout by its full ID later.

## Manual recovery of application-owned sessions

Manual restore recognizes codex-bots through its session ownership marker and
per-window bot and thread markers. Detached terminal placement, the selected
owner thread, the owner's recovery state and its live native command-catalog
capability must agree for a verified outcome. The live pane must also carry a
Codex process resuming the exact saved thread. The command catalog is read-only.
A surviving owned layout without the corresponding application evidence stays
held with `application_recovery=layout_only`.

To enable owner readback and incident-scoped recovery, create a user-owned
mode-0600 file named `restore-app-owners.json` in the selected Wake root. Map
the exact local tmux socket path to the loopback port of the owning codex-bots
instance. For example,

```json
{"/absolute/path/to/tmux/socket": {"codex-bots-port": 4781}}
```

`restore --all --preview` reads the owner and shows whether it accepts a retry
for the saved thread and missing-controller incident. An explicit restore uses
that owner's recovery API and its stable request identity. The owner's background
supervisor controls ordinary retries. An offline owner, unqualified executable,
changed thread, missing ownership markers or ambiguous placement can leave
recovery held. A retry whose result cannot be verified is reported as uncertain.

## Manual local placement

Manual local native recovery keeps the existing window identity and exact title.
It replaces a qualified empty shell in that tab, and creates a tab only when the
saved destination is absent. Same-title saved conversations and existing tabs
are assigned one-to-one in saved order; selecting a subset uses the same mapping
as a complete batch. Repeating restore leaves verified attached clients in place.

Saved numeric selectors refer to saved indices. `restore 5:scrapaper` instead
requires current index 5 and title scrapaper together, and one unique saved
conversation with that title. Duplicate saved titles require saved numeric
selectors or the complete batch. Use `--title '5:literal'` for a literal title
containing a colon. Conflicting explicit destinations reject the request.

Busy processes, typed drafts, unsupported prompt evidence and changed placement
remain held. Interrupted placement retains its original staged client for exact
retry; it does not start another client. Normal output is a compact summary;
`--json` retains full outcomes. These local placement rules do not change remote
SSH or application-owner recovery contracts.

The opt-in installed native fixture is
`scripts/restore_selection_acceptance.py --in-place`; supply the exact immutable
`--binary`, metadata `--catalog`, committed `--source` and private `--output`.
It uses disposable tmux resources and rejects provider requests.

Exact native restore uses the session in the selected home’s store as its
identity authority. A reboot, filesystem device/inode change or changed provider
login does not invalidate stored sessions. The current native backend must still
prove the exact saved conversation, home namespace and project root; an old
roster row or matching tab title alone is insufficient. Active-process, draft,
placement and immutable-client checks remain in force.


## Saved conversation catalog

`codex-wake sessions catalog list --home CODEX_HOME --cwd PROJECT --json`
reads recent saved native conversations, including unloaded sessions. Omit
`--cwd` to inspect all projects in the selected home, or use `--here` locally.
Use `--query`, `--archived`, `--limit` and the returned `--cursor` for bounded
search and pagination. `sessions catalog show --home CODEX_HOME --thread-id ID`
reads one exact saved conversation. The canonical `environment discovery catalog`
CLI path exposes the same operations.

The catalog is internal to Wake; it does not require codex-recent on PATH.
Default restore uses the same selected-home/project catalog. Native index
availability and scope are explicit; unavailable never means an empty store.
A changed store or scope invalidates a page cursor instead of silently mixing
pages. Reads neither load a native thread nor start a turn or client.

API and MCP expose `environment.discovery.catalog.list` / `.show` with the same
schemas. Protected API calls additionally require observe scope and a matching
home/host grant; transport actor metadata is separate from catalog results.
