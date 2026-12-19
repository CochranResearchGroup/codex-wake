# Local agents act as themselves through the MCP connection

Accepted by operator, 2026-12-17 (LOCAL-P295). A Codex or Grok local agent uses
the Wake MCP connection for every operation that acts as the caller: its own
wakes and schedules, messages, limits and handoffs. The command line is for the
operator and for read-only inspection. An agent whose session lacks the Wake
tools reports that; it does not assemble credentials to use the command line.

The reason is where caller identity comes from. The harness, not the agent,
stamps thread, session, call and turn identity on each MCP request over the
host's private connection, and the host keeps mailbox and root credentials in
server arguments. An agent that runs the command line or calls the controller
API supplies its own thread identifier, which is only a claim, or must hold a
readable credential. The controller API authenticates a token holder, not a
conversation.

Considered and rejected: skill instructions plus command line for all local
agents, which either weakens the caller check or hands each agent a credential;
and a controller API route, for the same reason. The cost of the MCP route was
the tool list every session reads. That is addressed by a small tool surface
and the operation catalogue, not by leaving the MCP.

Consequences: the operation catalogue owns the operation list and schemas, and
the skill owns when to use Wake, workflows and safety rules. Claude Code is not
a verified caller today and receives the same small tool surface for
inspection; verifying it is separate work. This ADR adds no deployment
authority.

A shared HTTP MCP endpoint was investigated (#900) and rejected for
caller-acting operations. Codex stamps the same identity on HTTP requests as on
stdio, but an HTTP endpoint accepts the same fields from any local program, so
there the identity is only a claim. The measurements are in
docs/dev/notes/0013-2026-12-17-shared-http-mcp-endpoint-research.md.

One client-side cost, found in review of the first slice: clients key approvals
and allow rules on the tool name. On the small tool surface every effect
operation outside the direct tools runs through one tool, so allowing that tool
once allows all of them. The server's own checks on schema, caller and grants
are unchanged and still run per operation.

Decided by operator, 2026-12-19: this is accepted. No operation gets its own
client approval. A direct tool is listed for convenience and reserves no
approval boundary, because the same operation is callable through the generic
tool; allowing that tool allows every effect operation. The server's checks on
schema, caller and grants are the boundary. Keeping high-risk operations as
direct tools was rejected because it would not restrict them, and a
server-side confirmation was rejected for lack of a specific unmet need.

Also decided, 2026-12-19: each operation has one tool name, its canonical
family path. The older names kept by the earlier rename are removed after the
small surface becomes the default, without a period where both work.

The operator confirmed that the full tool surface retires with the old
names immediately after #896 lands. Keeping full would preserve the very
aliases this change removes. Only the canonical surface retains the
one-release observation period after deployment under #898.

The controller API and both controller MCP transports follow the same
cutover. The portable client and repository callers move together. Bastion
is a test host and may be incompatible until its upgrade. This removes the
need for a dual-name release. CLI syntax, stored receipts and authorization
remain stable. Deployment stays separate under #897.
