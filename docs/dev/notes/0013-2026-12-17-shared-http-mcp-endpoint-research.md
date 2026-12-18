# Shared HTTP MCP endpoint for local agents: research

Work item: #900 (part of #894, plan 0295). Owner: primary. Priority: low.
State: DONE (research, not implementation). Dependencies: none.

## Question and boundaries

Could one shared Wake MCP endpoint over HTTP replace one server process per
client session without weakening the caller check that ADR 0013 relies on?

Primary sources: Codex source at tag `rust-v0.179.0` (the installed client is
codex-cli 0.179.0), Wake source on main, one disposable Codex run against two
throwaway probe servers, and a process listing of this host. No Wake runtime,
client configuration or installed release was changed. The Codex run used
`codex exec --ephemeral --ignore-user-config`, so it loaded no configured MCP
server and saved no conversation. The probe servers were written for this note,
bound to loopback, and stopped afterwards.

Stop criterion: each acceptance criterion of #900 answered with a cited source
or a recorded observation, plus a recommendation.

## Answer

Reject for now. Codex does send the same caller identity over HTTP, but an HTTP
endpoint cannot tell Codex from any other local program, so the identity stops
being evidence. The cost it would remove is also smaller than assumed: Codex
already runs one Wake server process for all of its conversations.

## Findings

### 1. Codex sends the same caller identity on HTTP as on stdio

Observed. One Codex turn called an `echo` tool on a stdio probe and on an HTTP
probe. Both `tools/call` requests carried the same `_meta` keys:

`callId`, `itemId`, `progressToken`, `sessionId`, `threadId`, `windowId`,
`x-codex-turn-metadata`.

The turn object carried `thread_id`, `session_id` and `turn_id` (with eleven
other fields) on both. Across the two calls the thread, session and turn values
were equal and the call identifiers differed. Both requests satisfy the shape
that `verified_native_caller` requires. The HTTP request carried no identity in
headers; its headers were `accept`, `accept-encoding`, `content-length`,
`content-type`, `host`, `mcp-protocol-version` and `user-agent`.

Source agrees. The metadata is built before a transport is chosen:

- `build_mcp_tool_call_request_meta` sets `callId` and the turn object. [S1]
- `with_mcp_tool_call_ids_meta` adds `threadId` and `sessionId` from the
  session at the call site. [S1]
- The connection manager and the client pass the object through unchanged for
  both transports. [S2] [S3]

One HTTP-only path exists: an embedder may register a request hook that edits
`_meta` or adds `x-` headers for `url` servers. No implementation of it exists
outside tests at this tag, and the turn fields are protected from it. [S3] [S4]

Limit: the source gives no stability promise for these keys. The nearest
statement reserves `x-codex-turn-metadata` and `threadId` "for host context on
every MCP server". [S5]

### 2. The trust basis is different

On stdio the Wake server is a child of the harness and reads requests from a
pipe that only the harness holds. The identity is believed because of who can
write to that pipe. Wake's own comment says the check "is not an authentication
mechanism for arbitrary HTTP clients or hostile same-UID code". [S6]

On HTTP the server accepts connections. Observed: a plain local HTTP request
with hand-written `_meta` reached the probe's `tools/call` exactly as Codex's
did, and nothing in the request distinguished the two. Any local program,
including an agent's own shell tool, can therefore claim any thread.

What Codex offers to close that gap:

| Option | Source | Why it does not restore the stdio basis |
| --- | --- | --- |
| Bearer token from an environment variable | [S7] | The token must be in the harness environment, which the agent's shell tools can read; the agent could then send a forged thread with a valid token |
| Static or helper-supplied headers | [S7] | Same: a readable credential, and it identifies a token holder, not a conversation |
| OAuth | [S7] | Authenticates an account, not a conversation |
| HTTP over a Unix socket with peer credentials | not present | Codex's HTTP transport takes only a `url`; no Unix-socket option was found (absence of evidence) [S7] |

This is the same reason ADR 0013 rejected the controller API route: it
"authenticates a token holder, not a conversation".

### 3. Present cost

Measured on this host, 2026-12-17, under load average about 22:

| Measure | Value |
| --- | --- |
| Wake MCP server processes | 8, about 44 MB resident each (353 MB total) |
| Of those, under Codex | 1, a child of the Codex app-server daemon, serving 20 attached conversations |
| Of those, under Claude Code | 7, one per session |
| Other stdio MCP servers under the same Codex daemon | about 20 each, one per conversation |
| Child processes per Wake tool call | 1 (`subprocess.run` of the command line) [S8] |
| Start cost of that child | 0.9 to 1.0 s wall, about 45 MB peak, for `--help` |

Codex already shares the Wake connection. Its connection pool shares
"compatible local stdio servers using MCP 2026-07-28" across conversations in
one process, the feature is stable and on by default, and HTTP servers are not
pooled. [S9] [S10] So for Codex, moving to HTTP would give up the sharing Codex
provides today and the pipe-based trust, and gain nothing.

The per-session processes belong to Claude Code, which ADR 0013 records as not
a verified caller. Seven processes at 44 MB is about 310 MB.

The larger recurring cost is the child process per call: roughly one second
and 45 MB each time, in every harness. It is independent of transport.

## Recommendation

1. Reject a shared HTTP endpoint for caller-acting operations. It is
   consistent with ADR 0013 and now rests on an observation, not an assumption:
   the identity arrives, but anyone local can send it.
2. Close the open fact in ADR 0013. Its last paragraph says HTTP would keep the
   decision "only if the harness stamps the same identity on HTTP connections,
   which is unverified". It is now verified, and it is not sufficient.
3. If process cost matters, look at the child process per call first. That is
   a separate investigation and needs its own ticket.
4. A read-only HTTP endpoint for harnesses that are not verified callers
   (Claude Code today) would not weaken any caller check, because those
   sessions have none. It would save about 300 MB here. Defer: the saving is
   small and it adds a listener to operate.

## Gaps

- One Codex version, one run, `codex exec` only. The interactive client and the
  app-server daemon were read in source, not probed over HTTP.
- The count of 20 conversations per Wake process is from a process listing; it
  was not confirmed that all 20 had used Wake.
- The MCP specification's rules on reserved `_meta` keys were not read.
- Child start time was measured with `--help` under load, not with a real
  operation on an idle host.

## Sources

Codex paths are under `codex-rs/` at
https://github.com/openai/codex/tree/rust-v0.179.0

- [S1] `core/src/mcp_tool_call.rs` lines 679-735, 1524-1606, 1703-1735
- [S2] `codex-mcp/src/connection_manager.rs` lines 1642-1730
- [S3] `rmcp-client/src/rmcp_client.rs` lines 526-531, 1267-1407
- [S4] `rmcp-client/src/request_hook.rs` lines 45-50, 137-208, 253-292
- [S5] `app-server/README.md` lines 302-308
- [S6] Wake `src/codex_wake/goal_supervision.py`, `verified_native_caller`
- [S7] `config/src/mcp_types.rs` lines 195-211, 305-315, 709-730; and
  https://developers.openai.com/codex/mcp
- [S8] Wake `src/codex_wake/mcp_server.py`, `CommandRunner._execute`
- [S9] `codex-mcp/src/connection_pool.rs` lines 1-5, 76-90;
  `codex-mcp/src/connection_manager.rs` lines 852-859
- [S10] `features/src/lib.rs` lines 1995-1998 (`mcp_connection_sharing`)
