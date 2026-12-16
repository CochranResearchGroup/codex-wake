# Stale shell titles block detached Wake recovery

The controlled operator-tab test was a failure: its wake was accepted before
detachment, its guard failed on candidate inventory, and attachment-only recovery
then failed with live_recipient_ownership_unverified. Operator manually restored
the frontend. Do not use a working operator session for another reproduction.
Private original journals retain effects, one accepted send and failed recovery.

A deterministic installed-dev48 regression reproduces the recovery error at
LiveWakeRestorer.prepare when complete inventory contains a stale title candidate
on a positively idle shell. Current presence, saved binding and restoration code
treat any candidate list as competing ownership, even without a native client.

The correction collects foreground-shell metadata and reuses existing placement
qualification: owned sleeping foreground shell, no children, no copy/alternate
mode or linked window, no native process birth. Only that positive evidence
excludes a not_codex title candidate. Missing/ambiguous client evidence alone
never qualifies. Possible live clients and incomplete snapshots remain held.
Placement retains its separate current checks before any effect.

Installed dev48 red: PYTHONPATH=tests <installed-python> -m unittest
test_wake_live_restore.LiveWakeRestoreTests.test_stale_shell_title_does_not_block_exact_saved_restore
failed with live_recipient_ownership_unverified. Source correction passes the
same regression and negative controls. A real isolated tmux bash shell generated
the stale candidate and passed existing process qualification; owned server was
removed in finally, zero provider calls. This is not real Codex detached-resume
or installed-release proof. Selected local suite results are in the PR.

No source installation or persistent-monitor changes performed. The separate
manual resume profile registration belongs to the earlier private diagnostic
receipt; it did not repair scheduler discovery. Attention new_action permission
and shared-supervisor uncertain outcomes remain separate boundaries.

Memory disposition: forbidden; user prohibited memory writes.
