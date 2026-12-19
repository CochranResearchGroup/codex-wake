# P295 | Small MCP startup surface with a browsable operation catalogue

Work item LOCAL-P295, spec #894. Owner primary / ecochran76. Priority normal.
Ticket state IN_PROGRESS. Branch feat/mcp-catalog-surface.
Problem: the native MCP server lists 557 tool names for 335 distinct operations
and publishes no server instructions. Claude Code lists every name in every
session and subagent (about 24,300 characters with its client prefix), so Wake
alone is about a third of the deferred tool list.
Outcome: an agent sees a small surface at startup, learns from server
instructions when to reach for Wake, and walks into an operation family only
when a task needs it. No operation is lost and no authority check moves.
Scope: `codex_wake.mcp_server` listing and dispatch, one catalogue module,
server instructions, a budget test, the skill references that name tools.
Non-goals: the external OAuth connector and controller HTTP tool lists; the
command line; renaming operations or filing the unfiled groups into canonical
families; removing any operation; release, deployment, or any change to an
installed runtime or client configuration.
Acceptance: see the section below. One serial lane, WIP1.
Definition of done: red/green public tests through an MCP client session,
focused suites, reviewed merge. Deployment and client configuration are separate
operator decisions.

State: OPEN

## Current State

Slice 1 is `src/codex_wake/mcp_catalog.py`,
the listing and dispatch change in `mcp_server.py`, `tests/test_mcp_catalog.py`
and a section in `docs/agents/unified-control.md`. The default surface is `full`,
so an installed runtime would list the existing 557 names plus five catalogue
tools until a host selects another surface. Slice 1 is merged as e36e7cfe and slice 2 as
e1f50a9f (see Slice 2 below). Remaining: slices 3 to 5. Nothing is installed or deployed. Origin: handoff
`~/.local/state/agent-work/codex-wake/mcp-catalog-cleanup/handoff-20261217T115515Z.md`.

## Baseline | 2026-12-17

Source origin/main 76d4693e, read from `SPECS` after `native_aliases(SPECS)`.

| Measure | Value |
| --- | --- |
| Published tool names | 557 |
| Distinct operations (same owner, verb, schema, read-only flag) | 335 |
| Operations published under two names | 222 |
| Name characters, bare / with `mcp__codex-wake__` | 14,846 / 24,315 |
| Description characters | 136,656 |
| Read-only / effect operations | 133 / 202 |
| Server instructions | none |

- No operation has more than two names. The second name always comes from
  `unified_contract.native_aliases`.
- 256 operations sit in the seven canonical families, 21 of them from the
  `unified` owner whose verbs are already canonical. 79 do not: frontier jobs/acceptance/attention/
  interactions (16), upgrades (13), goal limits and renewal (13), messages (12),
  root wake controls (6), resources (5), task briefs (5), and nine others.
  The catalogue places the root controls and `wake_owner_complete` under `control`.
  These have one name each and no canonical mapping.
- Canonical tab names contain hyphens where legacy names use underscores
  (`wake_environment_tabs_format_override-clear`, `wake_tabs_format_override_clear`).
- Callers of the 222 legacy names: `skills/` names 10 of them (24 references),
  `tests/` 51, `docs/` 171, `src/` 200. The installed skill copies under
  `~/.codex/shared/skills` and `~/.agents/skills` match the repository skill.
  No Codex or Claude Code configuration on this host names a Wake tool in a
  permission or allow rule.
- `CommandRunner.call(name, arguments, native_context)` already validates the
  schema and applies caller, grant and root rules per operation, keyed by the
  `SPECS` entry. Client-side annotations are advisory on top of that.
- The installed MCP library's `Server` accepts `instructions`.

## Design

### Catalogue module

One module owns the operation tree, built from `SPECS` at import: each
operation has one dotted path, one summary line (at most 80 characters), its
read-only flag, and every tool name that resolves to it. Canonical-family
operations use their canonical path. Unfiled groups keep their current name as
the path (`messages.send`, `goal_limits.set`, `upgrades.start`). The catalogue
is a projection: `SPECS` stays the authority for schema and dispatch.

### Surfaces

A host argument `--tool-surface` on `codex-wake-mcp` selects what `tools/list`
returns. It is never a tool argument.

| Surface | Listed | Tools | Name characters, bare / prefixed |
| --- | --- | --- | --- |
| `full` (default) | every name | 562 | 14,900 / 24,454 |
| `canonical` | one name per operation | 340 | 9,905 / 15,685 |
| `catalog` | catalogue and direct tools | 18 | 346 / 652 |

Every surface lists the five catalogue tools and publishes the instructions.
`tools/call` accepts every `SPECS` name on every surface, so a caller that
already knows a name is not broken by a narrower listing.

### Catalogue tools

- `wake_catalog(path?)`: children of a path with one summary line, operation
  count and read/effect marker each. No path returns the top level.
- `wake_search(query, limit?)`: operations matching words in path, summary or
  description.
- `wake_schema(operation)`: full description, input schema, read-only flag and
  admission note for one operation.
- `wake_read(operation, arguments)`: runs a read-only operation. Refuses an
  effect operation with `effect_operation_requires_invoke`. Annotated read-only.
- `wake_invoke(operation, arguments)`: runs any operation. Annotated destructive.

`operation` accepts the dotted path, the canonical tool name or a legacy tool
name. Both run tools call `CommandRunner.call` with the resolved `SPECS` name
and the caller's native context, so schema validation, caller identity, grants,
approval and idempotency behave exactly as for a direct call.

### Direct tools

Chosen from call counts. With operator permission on 2026-12-17, tool names
only were counted from Codex session logs under `~/.codex/sessions` and
`~/.codex/archived_sessions`: 1,645 Wake calls over 46 operations. Claude Code
logs held no Wake calls. Each call may be logged more than once, so the counts
rank operations and are not exact totals.

| Operation | Calls |
| --- | --- |
| `wakes.intents.file` | 340 |
| `wakes.schedules.show` | 317 |
| `wakes.intents.at` | 216 |
| `control.list` (`wake_list`) | 193 |
| `control.cancel` (`wake_cancel`) | 144 |
| `wakes.intents.after` | 98 |
| `wakes.schedules.list` | 84 |
| `environment.discovery.current` | 66 |
| `wakes.schedules.revise` | 24 |
| `wakes.schedules.register` | 20 |
| `wakes.schedules.cancel` | 15 |

Those eleven plus `messages.send` (9) and `messages.inbox` (7) are the thirteen
direct tools. They carry 93% of observed calls. Messages are kept for purpose,
not volume. 71% of calls used a legacy name such as `wake_native_file`; the
`catalog` surface lists the canonical name, so skill text must change before a
host selects it (slice 2).

### Server instructions (673 characters on `catalog`, 690 otherwise)

The `catalog` surface publishes the text below. `full` and `canonical` list
every operation, so there the sentence pair beginning "The listed tools" is
replaced by: "Every operation is listed as a tool; call it directly. To find
one, call wake_catalog to browse families or wake_search, and wake_schema
before first use. wake_read (no effects) and wake_invoke (effects) run an
operation by its catalogue path."

> Codex Wake resumes and coordinates agent work on this host. Use it to wake a
> conversation after a delay, at a time, or when a file appears; to run recurring
> schedules; to send tracked messages to another agent and await the reply; to
> find, read or steer conversations and terminal tabs; and to run multi-step
> programs with limits. For ordinary immediate work use your native tools.
> The listed tools cover daily use. Everything else is in the catalogue: call
> wake_catalog to browse families, wake_search to find an operation, wake_schema
> before first use, then wake_read (no effects) or wake_invoke (effects).
> Inspect the returned receipt before claiming an effect happened.

### Budget test

Through a real client session on the `catalog` surface: at most 20 tools, at
most 500 bare name characters, instructions present and at most 1,000
characters. On every surface: each `SPECS` operation is reachable from
`wake_catalog` at exactly one path, and each summary is at most 80 characters.

## Slices

1. Catalogue module, five catalogue tools, instructions, `--tool-surface` with
   default `full`. Budget test. Implemented.
2. Skill text: canonical direct tool names, catalogue paths, the catalogue
   start, and the per-harness fallback rule. References drop argument detail
   that `wake_schema` returns. Coordinate with the session that has
   uncommitted skill edits in the primary checkout.
3. `catalog` becomes the default surface; `full` and `canonical` stay as
   opt-ins. Tests that read the default listing move to an explicit surface.
4. Operator-authorized deployment and observation in Codex and Claude Code.
5. One release later, remove `full` and `canonical`.

## Acceptance

- `catalog` surface meets the budget; `full` surface still lists all 557 names.
- An effect operation called through `wake_read` is refused before dispatch.
- A call through `wake_invoke` and a direct call of the same operation with the
  same arguments and caller context produce the same `CommandRunner.call` inputs.
- A legacy name, a canonical name and a dotted path resolve to one operation.
- A Grok-runtime caller is refused through the catalogue exactly as directly.
- Existing MCP test suites pass unchanged on the default surface.

## Decisions | 2026-12-17

The operator accepted the recommendations:

1. Read and effect invocation are two tools, `wake_read` and `wake_invoke`.
2. The direct set follows the call counts above.
3. The default surface stays `full`; a host selects `catalog` deliberately.
4. Legacy names leave narrower listings and stay accepted on call indefinitely.

Deferred, not decided: a separately enabled server for operator-only families
(proposed: not needed), and filing the 79 single-name operations outside the
canonical families plus the hyphenated tab names (a glossary decision).
Glossary terms were added later the same day; see decision 13.

## Decisions | 2026-12-17, design review with the operator

5. A local agent is decided per harness, because caller identity differs:
   Codex is a verified native caller, Grok is host-bound, Claude Code is not
   verified today.
6. The MCP stays the required route for Codex and Grok agents for every
   operation that acts as the caller. The harness stamps caller identity on the
   MCP request; an agent calling the CLI or the controller API supplies only a
   claim or must hold a credential. The CLI is for the operator and read-only
   inspection.
7. Claude Code gets the `catalog` surface. Claude Code as a verified wake
   sender and recipient is a separate later feature.
8. The skill tree owns when to use Wake, workflows and safety rules. The
   operation catalogue owns the operation list and schemas. The skill refers to
   operations by catalogue path and names only the direct tools.
9. The skill states the fallback by harness: an agent whose session lacks the
   Wake tools reports that and does not assemble credentials for the CLI.
10. Maintenance families stay behind the catalogue; no operator-only server.
11. This work fixes context overhead. Process overhead (one server process per
    session, one CLI child per call) is a separate investigation of a shared
    HTTP MCP endpoint. Open fact for it: whether Codex stamps caller identity
    on HTTP MCP connections.
12. After slice 2, `catalog` becomes the default surface. `full` and
    `canonical` remain explicit opt-ins for one release and are then removed.
    This supersedes decision 3 for the end state.
13. `GLOSSARY.md` gains Local agent, Operation catalogue, Tool surface and
    Direct tool.

## Validation gaps

- Client approval granularity on the `catalog` surface. Clients key approvals
  and allow rules on the tool name, so one approval of `wake_invoke` covers
  every effect operation that is not a direct tool. Server checks are
  unchanged. Decide before slice 3 (#896): accept, widen the direct set for
  high-risk operations, or require a server-side confirmation for them.
- How Codex presents server instructions and a browse-and-invoke surface.
- Whether any saved flow or program definition stores a tool name rather than
  an operation id.

## Validation | 2026-12-17

Base origin/main 76d4693e, slice 1 uncommitted in the branch worktree. Tier:
focused. Runner `PYTHONPATH=src python tests/run_unit_tests.py discover -s tests -p FILE`.

- Red first: all nine `test_mcp_catalog` tests failed on the unrecognised
  `--tool-surface` argument before the implementation, then passed.
- Primary-checkout `.venv` interpreter: `test_mcp_catalog` 9, `test_lifecycle_mcp`
  3, `test_a2a_mcp` 2, `test_release_remediation` 4, `test_wake_control_mcp` 11,
  `test_goal_limits_mcp` 2, `test_tab_targets_mcp` 1, `test_command_parity` 2,
  `test_unified_lifecycle` 2, `test_local_control_wiring` 2,
  `test_profile_transport_parity` 4, `test_session_binding_transports` 1,
  `test_session_identity_config_transports` 1, `test_harness_callers` 10,
  `test_ci_scope` 1: all OK.
- `test_tab_contract` failed there with `No module named 'msgspec'`, a missing
  dependency in that environment. With the installed release interpreter
  (0.22.0.dev48-422a4b39, `PYTHONPATH=src`) it ran 6 tests OK, and
  `test_mcp_catalog` ran 9 OK.
- `ruff check --select F821,F822,F823 src scripts tests .codex/hooks` passed;
  `compileall -q src tests .codex/hooks` passed; `scripts/check_policy_wiring.py` PASS.
- Not run: the comprehensive suite. One attempt reached 116 of 417 test files
  without a failure in several minutes at host load near 28 and was stopped.
  Hosted CI is not used. Not run: build, wheel install and smoke steps of the
  CI workflow, and any installed-runtime or real-client check.

## Tickets | 2026-12-17

Published under spec #894. Tickets own outcome and acceptance; this plan keeps
execution detail.

| Ticket | Slice | Blocked by |
| --- | --- | --- |
| #899 Catalogue tools, instructions and selectable tool surface | 1 | none |
| #895 Skill names direct tools and catalogue paths | 2 | #899 |
| #896 Catalogue surface becomes the default | 3 | #895 |
| #897 Deploy and observe in Codex and Claude Code | 4 | #896, operator authorization |
| #898 Remove the wider surfaces | 5 | #897, one release |
| #900 Investigate a shared HTTP MCP endpoint | research | none |

## Rebase | 2026-12-17

Rebased onto origin/main ec82e54a and renumbered from 0293, which main had
taken. After the rebase, with the installed release interpreter:
`test_mcp_catalog` 9, `test_lifecycle_mcp` 3, `test_wake_control_mcp` 11 and
`test_ci_scope` 1 OK; `scripts/check_policy_wiring.py` PASS.

## Comprehensive validation | 2026-12-17

Tier: comprehensive. Head 315b6aa4 on base ec82e54a, installed release
interpreter, `PYTHONPATH=src python tests/run_unit_tests.py discover -s tests
-p 'test_*.py'`, host load about 36. Ran 3,231 tests in 2,256 seconds: 2
failures, 2 errors, 14 skipped. No retries inside the run.

Each of the four was rerun alone on this branch and on an unmodified copy of
base ec82e54a:

| Test | Branch alone | Base alone | Disposition |
| --- | --- | --- | --- |
| `test_restore_here_catalog` explicit current tab correction | error | error | Predates the change: `KeyError: 'recovery_association'` |
| `test_wake_network_native` missing binding holds input | error | error | Predates the change: import of `_provider_account_fingerprint` fails |
| `test_local_validation` planning header receipt | fail | fail | Predates the change: the planning audit reports 12 problems on base, including plans 0291 to 0293 without a recognised state line |
| `test_tab_formatting` pending session lease | pass | pass | Flaky under load; failed once in the full run |

This plan added a thirteenth audit problem in the measured head; its header now
carries a recognised state line and the audit is back to the base count of 12.
Not run: build, wheel install and smoke steps; any real client.

## Review | 2026-12-17

Code review of pull request 902 raised seven candidate findings. Acted on:
instructions are now built per surface; the client approval granularity cost is
recorded in ADR 0013, in Validation gaps and on #896; a fixture value that
carried the old plan number was renamed. Not acted on: `jsonschema` is already
a core dependency; the runner uses the tool name only to look up the operation,
so dispatch under the canonical name changes nothing; catalogue invariants fail
the test suite before a bad entry ships; no current description contains an
abbreviation that the summary rule would cut. `tests.test_mcp_catalog`: 9 OK.

## Integration | 2026-12-17

Pull request 902 merged to main as `e36e7cfe`; #899 closed. Before merging,
main was trial-merged into the branch: clean, and `tests.test_mcp_catalog`,
`test_lifecycle_mcp`, `test_wake_control_mcp`, `test_ci_scope` and
`test_command_parity` passed (26 tests) with the policy wiring check. The
comprehensive suite was not rerun on the merged tree. Nothing was installed or
deployed. The slice 1 worktree was removed; later slices start from their
tickets.

## Slice 2 | 2026-12-19

Ticket #895, branch `docs/issue895-skill-catalogue` from origin/main e584a225.
The uncommitted skill edits this slice waited for had reached main; the
caller-identity preflight they added for a command-line fallback is replaced
by the rule in ADR 0013.

- `skills/codex-wake/SKILL.md` gains a Route section: direct tools by listed
  name, every other operation as a catalogue path run through `wake_schema`
  then `wake_read` or `wake_invoke`, discovery from `wake_search` and
  `wake_catalog`, and the fallback by harness. A session without the Wake tools
  reports that.
- 53 legacy or unlisted tool names in the skill became direct tool names or
  catalogue paths. Argument templates that `wake_schema` returns were removed
  from `lifecycle.md`, `existing-goal-limits.md` and `resource-limits.md`.
- Command-line procedures moved unchanged from `workflows.md` to the new
  `references/operator-command-line.md`, labelled as the operator's. The agent
  mailbox and common-pattern sections are rewritten on the tools. Removed, not
  moved: the command-line mailbox sequences that pass capability files and the
  shell block that assembles bus root, actor capability and app-server
  endpoint. `docs/agent-to-agent.md` keeps the operator's mailbox commands.
- `tests/test_skill_tool_names.py` fails when the skill names a `wake_` tool
  that the `catalog` surface does not list, or a path under a catalogue family
  that resolves to nothing. Limit: a dotted name whose first segment is not a
  catalogue family is not checked.

Validation, focused tier, primary-checkout `.venv` interpreter, `PYTHONPATH=src
python tests/run_unit_tests.py discover -s tests -p FILE`: the new test failed
on 53 names before the skill edits and passes after (3 tests);
`test_mcp_catalog` 9 and `test_ci_scope` 1 OK; `scripts/check_policy_wiring.py`
PASS. `test_local_validation` has the planning-audit failure recorded above as
predating this plan; the audit lists only older plans. Not run: `ruff` (not
installed in that interpreter), the comprehensive suite, build and smoke steps.
Installed skill copies are not refreshed; that belongs to #897.

Open for the operator: tmux, app-server and OpenClaw wakes have no Wake tool,
so their command-line patterns are now presented as operator procedures. A
Codex or Grok local agent is told to use a marker file with the file wake for
process-exit and file-change triggers.

## Integration, slice 2 | 2026-12-19

Pull request 911 merged to main as `e1f50a9f`; #895 closed. The branch was
level with origin/main e584a225 at merge, and a review of the diff found no
defects. The comprehensive suite was not run on the merged tree. Nothing was
installed or deployed, and installed skill copies are unchanged (#897). The
slice 2 worktree and branch were removed. Next is #896, which needs the
approval-granularity decision first.
