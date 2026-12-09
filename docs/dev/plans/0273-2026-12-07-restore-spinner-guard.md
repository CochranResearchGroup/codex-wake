# P273 | Restore refuses volatile pane titles

State: OPEN
Qualification: SOURCE_VALIDATED

Local ticket, primary owner, priority high. Branch fix/restore-volatile-title. Scope: pre-launch terminal-context guard. Acceptance: animated pane-title changes permit qualified restore to reach launch; changed window identity still refuses. No live launch during diagnosis.

## Current State

The source correction is qualified and integrated through PR825. The historical validation and installed-effect limits below are retained.

The user's blanket local_evidence_unavailable was not reproduced on current dev45. The complete launch-blocked pinned-layout replay instead consistently reproduced stale_target for restoreable tabs. Tracing one fd1 attempt isolated another pane changing only its spinner title. Identity and binding stayed stable. Ranked hypotheses were volatile context fields, native identity drift and binding drift. Spinner changes in full-session equality proved the first.

A public LocalRecovery.reconcile regression failed in 0.007 seconds before the fix. The context comparison now excludes only pane_title, preserving all other fields plus fresh native identity and absent-binding checks. Regression checks both spinner acceptance and replacement-window refusal. Original historical generic error remains unproven; this repairs the currently reproduced resume blocker.

Validation: 16 related tests passed in 2.556 seconds; focused regression passes Python3.11 and3.12. Undefined-name lint, diff check and policy wiring pass. Live launch-blocked replay before:23stale_target,2launch_boundary,1unqualified,1attached. After:25launch_boundary,1unqualified,1attached. No launch or receipt write occurred in this replay. Source fix is ready for review; installed dev45 remains unchanged. Deployment must use the newly installed standalone lifecycle/signing workflow rather than editing release contents or bypassing its admission/rollback contract.
