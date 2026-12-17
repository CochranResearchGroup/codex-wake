# Local agents act as themselves through the MCP connection

Accepted by operator, 2026-12-17 (LOCAL-P293). A Codex or Grok local agent uses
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
inspection; verifying it is separate work. A shared HTTP MCP endpoint would
keep this decision only if the harness stamps the same identity on HTTP
connections, which is unverified. This ADR adds no deployment authority.
