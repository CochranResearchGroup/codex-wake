# Plan 0270 | Public Wake OAuth and private peer HTTP

State: OPEN
Spec: https://github.com/CochranResearchGroup/codex-wake/issues/799
Integration branch: feat/spec799-split-ingress
Base: 5f70b32bb5c0ec67d368b8638b4e98e5c2d38f5a

## Scope

Keep the existing Bastion OAuth issuer and Authelia realm on public HTTPS.
Separate the enrolled Wake peer transport onto private Tailnet HTTP without
changing custody. Retain HTTPS for mixed-version operation and rollback.
Use disposable Linux for restart qualification. Bastion remains running.

## Execution

| Ticket | Owner | Blocked by | State |
| --- | --- | --- | --- |
| #801 Public OAuth and MCP | Primary | None | In progress |
| #802 Private peer HTTP | cutover | None | In progress |
| #803 Pilot cutover | Unassigned | #801 and #802 | Pending |

The existing public DNS path returns HTTP 404 before the route reaches
Wake. The dedicated Bastion issuer and original message hub units are
both active. Preserve the active route and exact issuer authority for
rollback. Publish only the OAuth discovery, authorization, registration,
token, revocation, and MCP endpoints. Verify public peer and administrative
paths independently.

The staged route passed a 19-case path and method matrix through actual
Traefik in disposable Docker. The live publication and browser checks
remain pending operator authority. The three-hour allocation ends at
14:01 CST. Checkpoint by 13:50 CST.

The runtime rollout needs live authority and is distinct from source and
disposable checks. Record actual observed state for each peer. Do one
Standards and Spec review and one TDD remediation pass after the
implementation tickets close.

## Done

Both public and private entrypoints pass their isolated and pilot
acceptance, each peer cutover preserves custody, the ticket graph closes,
and the reviewed integration tip and verification are recorded.
