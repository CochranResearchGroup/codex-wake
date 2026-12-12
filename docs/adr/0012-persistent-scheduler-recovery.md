# Enabled schedules own scheduler availability

Accepted by operator, 2026-12-12 (LOCAL-P288). Enabled persistent schedules require
scheduler progress unless durable explicit stop or bounded maintenance applies.
A stopped process, including clean SIGTERM exit, does not establish operator intent.

A native watchdog independent of the supervisor observes every60seconds. Two failed
checks admit bounded recovery; three unsuccessful attempts escalate and require
explicit rearm. Fresh completed scheduling progress, not PID existence, proves
recovery. Default maintenance15minutes with explicit bounded extensions; qualified
time uncertainty holds expiry-dependent effects. Reboot and upgrades preserve
intent and incident history and verify demand instead of preserving accidental
inactivity. Local receipts remain authoritative if configured Slack delivery fails.

Recovery cannot rebind accounts, bypass recipient identity/authorization, reset
budgets, duplicate occurrences, or alter missed/overlap policy. Identity-held work
is diagnosed separately and must not prevent later schedule evaluation. Native
acceptance must cover real service lifecycle in disposable state before working
account installation. This ADR adds no production deployment authority.
