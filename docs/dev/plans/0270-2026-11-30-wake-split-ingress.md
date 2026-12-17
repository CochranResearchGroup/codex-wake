# Plan 0270 | Public Wake OAuth and private peer HTTP

State: CLOSED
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
| #801 Public OAuth and MCP | Primary | None | Validated and closed |
| #802 Private peer HTTP | cutover | None | Validated and closed |
| #803 Pilot cutover | busy_dnd | #801 and #802 | Validated and closed |

The existing public DNS path returns HTTP 404 before the route reaches
Wake. The dedicated Bastion issuer and original message hub units are
both active. Preserve the active route and exact issuer authority for
rollback. Publish only the OAuth discovery, authorization, registration,
token, revocation, and MCP endpoints. Verify public peer and administrative
paths independently.

The staged route passed a 19-case path and method matrix through actual
Traefik in disposable Docker. The operator approved live publication and cutover. The separate
public route went live through normal DNS. Disposable Chromium with no
Tailnet interface completed Bastion Authelia consent and a PKCE exchange.
It read 63 saved records, denied a different target, and renamed and
restored the pilot tab through MCP. Anonymous MCP returned 401. Public
peer and admin paths returned 404. A temporary tunnel connected the
scoped test poller, and it exited after restoring the original tab. The initial three-hour allocation was checkpointed before its cutoff.
The later direct approval authorized the bounded live rollout.

The runtime rollout needs live authority and is distinct from source and
disposable checks. Record actual observed state for each peer. Do one
Standards and Spec review and one TDD remediation pass after the
implementation tickets close.

## Peer transport checkpoint

Worker tip `79332212` was integrated as `b41b9022`. Thirteen transport
and OAuth tests passed on the integration branch. The disposable Linux
test exercised actual HTTP sockets on isolated interfaces named
`tailscale0`, private and co-located management claims through the same
hub process, exact reply and receipt provenance, a retained delivery after
restart, local wake continuity, and wrong or revoked credential denial.
A LAN-side container could not reach the listener. A backlog of
eighteen 64 KiB messages drained across bounded pages.
Existing HTTPS peer tests and journal rollback passed in the worker lane.
A temporary real Cooper-to-Bastion Tailnet probe returned HTTP 204;
the Bastion LAN address refused. The probe listener exited. Installed
unit qualification is recorded below.

For cutover, configure the same-domain issuer with separate Tailnet
and optional co-located loopback peer listeners. Switch the remote peer
to explicit Tailnet HTTP and the same-host peer to explicit loopback
HTTP. Pin each message journal to the original HTTPS hub identity.
Keep the previous config and binary for rollback. Avoid running two
management processes for a single request rendezvous. The private
peer listener and public OAuth handler used for the same management
request must share the same in-process owner.

## Live pilot checkpoint

The same-domain issuer, remote Cooper Tailnet spoke, and co-located
Bastion loopback spoke ran the qualified pilot wheel from `81775880`.
Cooper switched first, demonstrated mixed HTTPS and HTTP, and rolled
back once before both peers migrated. The original work kept its exact
ID, deadline, and journal identity and produced one native completion.
Its linked reverse reply produced one native completion after migration.
The old HTTPS message service remained available for rollback. The public
connector briefly returned 502 during its dedicated restart and recovered.
Bastion stayed running. Public MCP then reached Cooper directly through
the new private management listener, read 63 records, denied another
target, and restored the original tab after a rename.

## Review and remediation

One Standards and Spec review covered `5f70b32b...66512f22` after the
implementation tickets closed. Both axes found that private bind errors
could prevent public OAuth startup. The Spec axis also found a regression
in HTTPS management credential-file whitespace handling. The Standards
axis caught a test port reservation race and a possible route-ownership
duplication. The remediation removes the port release race and verifies
the public/private boundary. The explicit route filter stays in place.

One TDD pass reproduced startup failure and credential rejection with
`PYTHONPATH=src:tests python -m unittest test_wake_network_peer_transport -q`.
Public startup now proceeds independently. Private listeners retry and
share the same hub owner once bound. Credential files normalize bounded
surrounding whitespace without expanding the enrolled token format.
The final focused run passed 16 transport, OAuth, message, and
management tests with three disposable PostgreSQL databases. An initial
combined run had one intermittent control-only mailbox assertion failure;
the single repeat passed all 16. The live pilot remains on the
pre-review wheel pending separate integration and release.

## Done

Both public and private entrypoints pass their isolated and pilot
acceptance, each peer cutover preserves custody, the ticket graph closes,
and the reviewed integration tip and verification are recorded.

## Adoption onto current main | 2026-12-17

Found unmerged during worktree consolidation: issues #799 and #802 are closed,
but this branch never reached main and no installed release on Cooper carries
the peer listener. Rebased onto origin/main 2c37b9c1. Conflicts resolved in
external_connector.py (kept `routes_for`, kept main's release admission),
wake_network_spoke.py (hub identity from `hub_identity`, main's earlier
directory read kept) and ROADMAP.md.

Integration fix: main added release admission after this branch was written, so
private peer apps would have accepted writes during a release activation.
`wake_network_peer_listener.private_app` now builds them under the same
AdmissionMiddleware; test red then green.

Validation, interpreter release dev48-422a4b39 with PYTHONPATH=src:tests:
test_wake_network_peer_transport, test_external_oauth_connector,
test_unified_connectors, test_portable_spoke and test_wake_network, 25 tests OK,
1 skipped. NOT validated: test_wake_network_messages, _management and _restore
skip without disposable PostgreSQL databases, and this host has no PostgreSQL
binaries; they cover the resolved spoke hub-identity path. One error in
test_wake_network_native also fails on unmodified main. No installation or live
network change was made. Gate before merge: run the PostgreSQL-backed suites.

## PostgreSQL-backed validation | 2026-12-17

Source 08b288a8. Disposable PostgreSQL 17 container on Cooper (tmpfs data,
loopback port, generated credential, removed afterwards) with three empty
databases; throwaway venv with this source and psycopg 3.3.10.
`unittest -v test_wake_network test_wake_network_messages
test_wake_network_management test_wake_network_restore
test_wake_network_peer_transport test_wake_network_native`: 10 tests, 9 OK,
none skipped, 1 error. The error is test_wake_network_native missing-binding
hold (ImportError `_provider_account_fingerprint` from wake_live_restore); it
fails identically on origin/main 18912e24 against fresh databases, where the
same suites without peer transport ran 5 tests, 4 OK. The gate recorded above is
met. Not exercised: a real Tailnet interface or a second host.

## Merge and installation | 2026-12-17

PR #892 squash-merged as df4d3700 and installed on Cooper as
0.22.0.dev48-df4d3700 (launchers, controller, tab monitor, supervisor and
watchdog). 72 installed tests OK, 2 PostgreSQL-gated skips. The release carries
the peer listener, but nothing serves it: codex-wake-connector.service is
inactive and pinned to 0.22.0.dev48-181043a9, and the network pilot units use
their own releases. Starting or repinning those needs separate authorization.
Evidence: docs/dev/evidence/plan0270/deployment-df4d3700.json.
