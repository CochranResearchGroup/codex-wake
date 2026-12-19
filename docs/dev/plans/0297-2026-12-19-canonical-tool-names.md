# P297 | One tool name per operation

State: CLOSED

Work item LOCAL-P297 under #894. Owner primary / ecochran76. Priority normal.
Ticket state DONE. Branch refactor/297-operation-owners. #896 and the
ADR 0013 decision landed in 72514dcc.

## Current State

Slice 1 merged in #915. Slice 2 at 43399cea removes duplicate registrations
on the protected and local transports. Stable handler and receipt IDs remain
private. See RUNBOOK.md for the comparisons and deployment limits.
The original baseline at 72514dcc contained 557 native names for 335
operations. Nine of 13 direct operations can have effects. The baseline
includes unfiled operations. The five catalogue tools are separate.

ADR 0013 and P295 supersede the old #898 promise to keep legacy names.
Retire them and full together here. Only canonical remains for one release
of observation after deployment. Use canonical for the #897 wider rollback
exercise. The checked-in skill is ready. Refresh installed copies alongside
the authorized release because four installed files reference ten retired
names. Verify fresh clients before retiring the old runtime. No tracker,
installed, live or CLI changes in this slice.

## Scope and acceptance criteria

### Slice 1 | Remove old MCP names after #896

Freeze the base mapping from each accepted name to its operation, including
unfiled operations. Compare operation sets and schemas across the cut.
Remove 222 old names and the full selector together. Preserve the canonical
MCP spelling and dotted catalogue path for each operation. Keep catalog
as default and canonical as the explicit wider listing. Update instructions,
operator docs, skill examples and tests in the same change.

Test via MCP listing, direct calls and both catalogue run tools. Check all
retired names fail lookup without dispatch, with useful discovery guidance.
Reject full explicitly. Verify all 335 baseline operations still resolve,
including unfiled ones. Check startup budget, read/effect separation,
caller refusals and grants. Use fixtures for effects. No alias grace period.

### Slice 2 | Delete internal name translation

Retire duplicate names on protected and local /operations and /mcp together.
Move first-party callers with them. Test old requests fail before dispatch,
canonical schemas and scopes match, and receipt owner identifiers survive.
Allow version skew to fail until bastion upgrades under #897. No grace period.
Keep CLI command syntax. Remote requests use canonical wire operations.

After slice 1 passes, rename internal adapter groups to the canonical
families. Trace native, local and protected operation consumers, schemas,
scope lookups and capability descriptions before deleting PREFIXES,
canonical, original, api_aliases, local_aliases and obsolete native alias
generation in unified_contract.py. Preserve operation ownership, receipts,
authorization and existing CLI behavior. Verify no live imports or call
sites remain. Compare capability, scope and dispatch fixtures for all
affected families and rerun slice 1 tests.

## Non-goals

No operation deletion, extra approval mechanism, Grok discovery changes,
installed edits or CLI cutover. Keep CLI_ALIASES, expand_cli and parser
behavior until a separate plan after both slices. That future plan must
migrate callers first, leave unfiled commands alone and retire the CLI-only
adapter after seven days with no new logged uses. No such adapter for MCP.

## Definition of done

For each slice record exact base and result commits, operation and spelling
diffs, focused red/green tests, local validation and review in RUNBOOK.md.
Stop on lost operations, changed grants or unresolved consumers. Close
after both slices integrate and remaining #898 scope is clear.
