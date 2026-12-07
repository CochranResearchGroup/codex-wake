# P272 | Equivalent client image rejected during restore

State: CLOSED. Local work item; owner primary. Priority high. Branch fix/restore-equivalent-client, base fc085703. No dependency beyond deployed restore.

The installed read-only preview holds the live wake tab with native_attachment_scope_changed. Its socket, cwd, owner, account/endpoint and attachment-generation checks pass. The standalone client and app-server package contain identical SHA-256 images at separate inodes; samefile incorrectly rejects the client.

Acceptance: a byte-identical separately installed client qualifies as the existing attachment; changed binary, scope or attachment generation still holds. Test through the binding boundary with an actual separate executable process. Live checks remain preview-only. No automatic session restoration is authorized. Main dirty work is preserved. Retain this checkout through regression validation and release custody; release after clean verified remote custody.

Ranked hypotheses were socket representation, executable/cwd mismatch, and account/process validation. Narrow live probe isolated only executable samefile=false; SHA-256 equality proved equivalent content and the saved build hash matched. The one-tab CLI preview is the original red feedback loop. Next: failing real-process regression before production edit.

The real-process regression initially exposed copied-Python library setup and missing fixture binding_status; after correcting those test inputs it failed at the exact unknown-versus-ready assertion in 0.131s. Production now accepts samefile or the bounded cached process-image digest matching the saved native build. The existing identity() guard independently verifies the saved launch executable digest. Changed images, sockets, cwd, account and attachment generation remain rejected. Regression passes Python 3.11/3.12; 15 related restore/history/recovery tests, undefined-name lint and policy wiring pass.

Live source preview clears all native_attachment_scope_changed holds: 24 already_attached, one restoreable, five layout_present, five independently held. Counts can change with live tabs. The wake tab is already_attached. No live restore was executed. Previous operator PR/review/merge/deploy authorization continues for this corrective feature slice.

Self-review against current-main fixed point: Standards accepted zero findings; Spec accepted zero missing safeguards. The change reuses the existing bounded image-digest cache, introduces no new identity authority and leaves same-file fast-path behavior unchanged. P272 source acceptance is complete; corrective deployment readback is recorded on PR #824 and in user-scoped qualification receipts.
