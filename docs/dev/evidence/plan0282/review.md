# P282 review

Frozen comparison: git diff25b0b51b...6cde33ae. Commits20dfd716/6cde33ae.
Spec: Plan0282, LOCAL-P282 and operator capability-only correction. Standards:
AGENTS, policies0003/0005/0006/0014/0016, docs/agents/runtime-proof.md and
codex-stack.md; no CONTRIBUTING or CODING_STANDARDS file found. Primary serial
Standards and Spec review; no delegated workers. Smell baseline considered.

## Standards

R1 blocking accepted: current literal/tenant registration metadata did not hash
selected bytes before capability execution, and unchanged metadata could hide
changed bytes between identity read and launch. Public preview red changes only
selected executable bytes during native thread read; expected recovery_build_changed,
observed restoreable. Now hash current selected executable on every selection
revalidation; missing/changed bytes hold before capability/launch. Existing
bounded stat-generation hash cache reused. No version checks introduced.
No other accepted hard-standard finding or consequential baseline smell.

## Spec

R2 blocking accepted: family-name-only classifier treated custom paths under an
installer-named directory as stock, contrary to preserving custom/modified paths.
Public red uses app-server-daemon/custom/version/bin/codex; expected held, observed
restoreable. Require exact family/releases/version/bin/codex suffix, without a
version predicate. Custom paths retain captured behavior. R1 also protects stated
selection-byte invariant; same repair, no additional finding.

Closed-world remediation: five focused regressions green. Real selected-native
resume, idempotency, unchanged title/tab count and zero-provider cleanup require
the bounded installed acceptance receipt before merge/deployment. No broad review
restart is needed after these repairs. Standards1blocking/Spec1blocking remediated.

Installed sourcea291490d acceptance PASS7checks15.968s: real native restored exact
conversation in former tab, repeat single client, selected executable verified;
zero provider requests/owned leftovers. Installed16checks PASS11.743s,437source
files match package. Both accepted blockers remediated and locally qualified.
