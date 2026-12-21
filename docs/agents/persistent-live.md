# Persistent wakes: exact live restoration

`reopen_live` reuses a fresh, uniquely qualified exact-conversation attachment.
When no attachment exists, the existing `AgentResume` owner performs restoration:
its profile revalidation, common permissions, managed identity, durable intent and
uncertain-launch reconciliation remain authoritative. No fresh conversation or
background fallback is substituted. Opening a conversation with an active
background check waits rather than launching another client.

Inspect a recurring wake with `codex-wake wakes schedules show SCHEDULE_ID`,
controller operation `wakes.schedules.show`, or MCP `wake_wakes_schedules_show`.
The receipt gives the saved state, monitor and armed state, restoration
configuration, and uncertain delivery occurrences independently. A blocked
restoration leaves exact live attachment delivery available.

## Automatic enrollment and recovery setup

An ordinary Codex turn can enroll its session through the host's
`UserPromptSubmit` hook. Empty clients need no synthetic prompt. The hook
and CLI use the verified workspace's `.codex/wake` by default. A host can
set `CODEX_WAKE_WAKE_ROOT` to an absolute path and use that same root for
its MCP connection. The older `CODEX_WAKE_LIFECYCLE_ROOT` overrides the
hook alone when the shared variable is absent. If evidence is missing or
the inventory is busy, the prompt proceeds and a later turn can retry.
Wake-created workers enroll before assignment. A verified
resume refreshes the existing managed identity and respects explicit suppression.

A session using the verified MCP connection can ask to reopen itself without
first creating a recovery profile. Registration checks the active permission
policy, exact client, account home, working directory, endpoint and declared
terminal workspace. It can complete enrollment even when the hook was absent.
If setup is blocked, inspect the reason and repeat the original registration
with the same arguments and idempotency key once evidence is available.

Automatic recovery applies only to that wake or schedule revision. A cadence
change with an unchanged target carries forward the existing placement. Each
occurrence uses its own retained revision. The private recovery records do
not change other callers' profile grants. The monitor and restored client
must both run compatible code before claiming operational recovery.

## Operator repair

An operator can bind the saved conversation to an existing private resume
profile and managed enrollment.

```sh
codex-wake wakes schedules bind-restoration SCHEDULE_ID \
  --profiles /absolute/private/resume-profiles.json \
  --managed-agent-id agent_EXACT_ID --profile PROFILE \
  --bus-root BUS_ROOT --operator-capability CAPABILITY_FILE
```

For a pending native one-shot wake, an operator can use the existing wake ID
directly from the CLI. Select the same wake root used for registration.

```sh
codex-wake --wake-root WAKE_ROOT schedules bind-restoration --wake-id WAKE_ID \
  --profiles /absolute/private/resume-profiles.json \
  --managed-agent-id agent_EXACT_ID --profile PROFILE \
  --bus-root BUS_ROOT --operator-capability CAPABILITY_FILE
```

The command reads the saved target under the wake lock. It requires an
enrolled conversation and a matching profile. Binding affects the conversation
and therefore other `reopen_live` wakes for that conversation. It leaves the
trigger, original delivery window and other pending wakes unchanged. Recheck
the original registration with its original idempotency key and arguments.
A configured binding alone does not prove monitor readiness or tab restoration.

An admin owner with control of the exact schedule target can call
`wakes.schedules.bind_restoration` through the controller API or its MCP
tool `wake_wakes_schedules_bind_restoration`. The operation pins the
native conversation, Codex harness, working directory, and the profile's
account home and filesystem identity in `WAKE_ROOT/wake-live-restore.json`.
The account home identifies the selected Wake Codex account configuration.
An OpenAI conversation tied to a named managed profile or explicit profile
home also requires a matching local cached ChatGPT account claim. Binding
stores only a digest. A changed or unavailable claim holds restoration.
The cached claim does not verify a current provider login. The existing
version 1 mappings without identity evidence still work and display
`configured_legacy` with an unpinned account.

For recovery when the entire Byobu/tmux server is gone, the profile must include
its absolute `tmux_socket`, and the existing private `controller-tabs.json` must
already declare that exact socket as a tmux/Byobu workspace. The original client
generation must be confirmed gone, the pinned socket absent, native inventory
available, and no loaded/ambiguous owner present. The shared mode-presence observer
checks this evidence; incomplete connectivity alone cannot authorize restoration.
The existing `TerminalSessions` owner then ensures the declared session container
before `AgentResume` opens the exact conversation. Both operations retain durable
crash fences; an uncertain result never launches a replacement automatically.

The profile file is the existing `agents resume` configuration. It identifies the
harness, working directory, app-server endpoint, destination tmux/Byobu session,
timeout and optional Codex home. Update the binding/profile only from verified
runtime settings; neither the registration prompt nor model arguments may choose
this private host configuration. The selected configuration is read again for each
restoration and immediately before effects. The managed conversation, profile and
current native metadata must agree on identity and directory. A missing directory,
unsupported harness, unconfigured destination server, missing enrollment or
unqualified workspace move holds restoration; these are not reasons to substitute
another profile, directory, session or conversation.

The host mapping grants no permission. Dispatch supplies only its admitted frozen
permission context and original occurrence/deadline to the internal adapter.
`wake.new_tab` and the existing resume permission remain checked under current
common policy; they are rechecked before terminal commands. Existing task and
resource ledgers are preserved. An uncertain launch keeps its original durable
intent and is reconciled without another launch.

Source qualification for #613 uses `LiveWakeRestorer.prepare` and the real existing
resume owner, inventory and permission store. The missing-server check also uses
the real terminal-session owner and a temporary isolated tmux socket/container.
Native-reader and Codex-launch effects are replaced at their external boundaries;
no Codex/provider process or production tab is launched. The isolated server is
removed by exact socket after the check. This is not installed-runtime or
live-provider acceptance.
