# P274 | Reconcile uncertain formatting lease writes

State: OPEN
Validation: SOURCE_VALIDATED

## Current State

Local work item, primary owner, priority high. Branch fix/activity-lease-custody. Scope: exact session-format renewal intent and readback. Acceptance: a native clock write followed by lost readback recovers automatically; genuine divergent session options still pause. No production fault injection.

Live evidence: native activity was active while observation initially timed out; native feed later recovered. Formatting remained frozen due manual_session_style; actual managed clock was seven seconds newer than saved receipt while status-interval matched. Supported formatting resume restored activity stars. Exact historic interruption remains unknown.

A public disposable-tmux refresh regression injects a timeout after successful write-session. Next refresh falsely pauses with manual_session_style in0.409s. Ranked hypotheses: write/receipt gap, another formatter, clock jump. Changing only post-write response delivery reproduces first hypothesis. This demonstrates a cause consistent with the live mismatch, without proving that exact historical interruption.

Persist exact intended session values before effects; reconcile only exact full readback on retry. Different values still hold. Existing state allows additive fields. Preserve original rollback baseline, no guessed clocks or production authority changes. Native-feed bootstrap work independently merged as PR827 and is not part of this slice. Retain taskcheckout until sourcevalidation/custody then release.

The lost-response regression now passes; a divergent status-interval remains untouched and pauses. Both focused checks pass Python3.11/3.12. Initial broader formatting selection27checks passed15.303s; final selection includes the added manual-edit case. Undefined-name lint, policy wiring and diffcheck pass. Publication carries source custody; installed monitor is unchanged pending integration/deployment. No production fault injection or dynamic activity fabricated.
