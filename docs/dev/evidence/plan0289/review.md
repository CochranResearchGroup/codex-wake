# P289 review

Fixed point: origin/main 1ae43b6900839855ce8a1ad4cd263ab0872cb8a7.
Diff: git diff origin/main...HEAD. Specification: operator batch JSON,
LOCAL-P289 plan, and GitHub #826 surviving-client reuse and retry idempotency.
Primary reviewed both axes serially; no independent evaluator claimed.

## Standards

No accepted code blockers. Read policy0005/0006/0016/0017/0021 and skill smell
baseline. Three existing modules retain their responsibilities; no new runtime
state schema, provider path or abstraction. Validation covers public assignment,
real native reconciliation, exact attachment and saved mirrors.
Publication metadata gap accepted as blocking and resolved before publication:
link #826, add roadmap/lane projection, bump installed CLI candidate to dev47.
No CONTRIBUTING, CODING_STANDARDS or PR template exists in this checkout.

## Spec

No accepted blockers for the bounded alias fix. Current discovered replacements
no longer inflate saved multiplicity. Explicit saved mirrors remain marked;
--here disambiguates with exact current attachment evidence. A pending selected
conversation only bypasses historical placement comparison after exact native
binding reports ready; absent, unknown and duplicate bindings keep their fences.
Fixture verifies preview, receipt completion, unchanged windows and one client
per conversation. The original all-tabs generic error remains unproven and is
not represented as repaired. No production launch, cleanup or install authorized
by this PR. #826 is wider and stays open.

Accepted code findings: Standards0; Spec0. Publication metadata resolved.
