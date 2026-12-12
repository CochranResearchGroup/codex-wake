# P287 | One-to-one recency recovery for unbound tabs

Work item LOCAL-P287. Owner primary. Priority high. State OPEN.
Branch fix/shared-cwd-recency-recovery; one serial lane. Dependency P286 shipped.
Operator correction: recorded session/tab bindings win; absent bindings must fall
back to recency even for several tabs sharing cwd. Their order may be mixed up.
A zsh shell is eligible; shell/foreground safety still governs actual input.
Outcome: newest distinct eligible stored sessions assigned deterministically to
unbound tabs by current tab order. Same pool for --here and saved batch recovery.
Known bindings and outstanding launch intents reserve their sessions; no duplicate
assignment or inferred cross-home/cross-host pairing. Exact selected stock build
capability remains the only build gate. Reuse existing tabs/names.
Seams: public select_current/resolve with private real tmux/native SQLite, then
installed real-native restore journey and read-only operator preview.
Non-goals: force active work, discard uncertain receipts, alter SSH routes or
native versions, manual session-ID questions for mere cwd multiplicity.
Checkout owned primary until qualified delivery/custody; preserve dirty main and
all unrelated worktrees. Tests first, one vertical slice at a time.

## Current State

Prior conservative ambiguity policy superseded by this explicit operator choice.
Implementation beginning; no operator tab effects. Current-ID precedence and
fresh-page catalog fixes retained. Recency is inferred recovery, not verified
historical identity. Capture inferred assignment as soon as restore launches so
future calls use exact binding rather than a fresh shuffle.

## Installed-preview follow-up

First PR870 deployed6febe1b1. Read-only fleet result preserves im1/im3 and mail
bindings but finds R2 bound-peer destination stealing and R3 pending-ID recency
veto. Reproduced at public seams and fixed in same lane; native/focused exact
qualification and follow-up release pending. First release retained as rollback.
