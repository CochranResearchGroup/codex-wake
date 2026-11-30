# Separate Wake client ingress from peer transport

Public HTTPS serves the exact OAuth and MCP routes for the Wake hub. Keep
the registered issuer, resource and callbacks. Bastion Authelia supplies
interactive identity and Wake grants scopes for exact targets. Public
ingress must not forward peer exchange or enrollment routes.

An explicitly configured peer listener uses HTTP within Tailscale's
encrypted network. The listener must verify the intended Tailnet interface
and address, and every exchange still requires the exact enrolled peer
credential. Direct, pinned peer connections have no proxy, redirect or
implicit cleartext fallback. HTTPS remains supported during cutover.

Both transports use the same hub custody and live management owner. An
endpoint change does not change a peer, recipient, message identity,
original deadline, or durable journal. The recipient continues to own
effects and receipts. Keep an explicit rollback path while migrating each
peer.

This supersedes ADR 0009's transport selection for this rollout. Its
custody, ownership, recovery and client authorization rules still apply.
