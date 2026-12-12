# P287 | One-to-one recency recovery for unbound tabs

Work item LOCAL-P287. Owner primary. Priority high. State CLOSED.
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

## Delivery

PR870 and872 retained as earlier releases. Final PR873 merged/deployed3bbfdf09.
39 exact merged installed tests PASS45.068s; stock native shared-cwd7checks and
injected-crash3checks PASS at equivalent runtime39ff2ed4.431 installed source files
match;33 dependency versions unchanged. Stock binary unchanged, capability-gated.
Recorded bindings win; otherwise distinct newest eligible sessions are allocated
one-to-one across current same-cwd homes, accepting uncertain historical order.
Current names/index changes and old pending aliases do not hide current bindings
or widen selection. Existing homes/names reused; exact launch intents retained.
No operator input, restore or association writes. See evidence/plan0287 validation,
review and deployment. Initial final activation rolled back when one shell pane
vanished; protected native births unchanged. Fresh identical guard activation
preserved31native clients/33panes. Controller/monitor/supervisor use final prefix;
connector's preexisting inactive state preserved. Supervisor was active at fresh
baseline (earlier releases had preserved it inactive); no activation started a
stopped unit. Actual installed im1/im3 read-only preview completed with2distinct already-attached
sessions; no invalid selection and no input effects.

## Limits

Recency is inferred recovery, not proven historical identity. Native-inventory,
uncertain prior launch, SSH route, app ownership and foreground-input guards remain.
No manual ID question for mere same-cwd multiplicity. No polling/daemon scan added.
Schema1 staging PID/birth metadata is optional; no migration or invented legacy
ownership proof. Review R1-R9 resolved with public regressions/real native journeys.
