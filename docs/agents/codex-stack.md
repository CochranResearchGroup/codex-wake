# Codex stack

AGENTS.md routes loading. docs/dev/policies remains durable policy; docs/agents
configures engineering skills. Preserve other harness instructions and unrelated
working files. Prefer structural graph discovery and prove the surface actually
used. Do not commit automatically: a commit requires operator authorization.
See codex-code-discovery.md and runtime-proof.md beside this file.

## Stock selection and title capability

Ordinary global stock registrations under the standalone installer's
`releases/VERSION-TARGET/bin/codex` layout follow that installer's `current`
selection automatically. They do not search arbitrary PATH or rewrite the build
manifest. The already registered installer scope is the trust anchor; reported
source is installer selection rather than invented download provenance. Existing
explicit per-account selections remain pinned. A host-owned global registration
can explicitly set `selection: pinned` to retain its literal executable.

Identity configuration checks the selected executable digest and native version
metadata, then uses a provider-free isolated TUI probe to observe an identity
item and rejection of an invalid title-item canary. It has no version allowlist
and no per-build approval step. Native29-character UUID prefixes are still
resolved uniquely against scoped native rows by the existing binding owner.

Cold capability observation is bounded to8seconds/1MiB and a separate scratch
home, no credentials or prompt. Successful observations are cached by executable
content, up to16entries; executable hashing has a32-entry stat-generation cache.
An unavailable probe reports unknown capability rather than granting authority
or caching a permanent unsupported version. Preview/apply retain build, registry,
settings and current authorization guards. An installer switch invalidates old
operation snapshots; this is concurrency protection, not per-version approval.

This lane qualifies Linux standalone installations. Other installer layouts
retain their existing pinned behavior; no new Windows/SSH qualification claim.
