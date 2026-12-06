# Diagnose recorded schema and permission failures

State: CLOSED
Local work item P271. Owner primary. Branch fix/restore-suite-failures, base 30cf4372.

## Current State

All reproduced failures are explained and repaired. Comprehensive Python 3.12 discovery at 1952737a passes 3,044 tests in 1,123.413 seconds with 16 environment-dependent skips. Focused Python 3.11 checks pass. Main and unrelated work are preserved. Publication is on fix/restore-suite-failures; integration and deployment remain separate.

## Scope and acceptance

Reproduce and minimise the previously recorded schema and permission failures, verify the relevant contracts, repair confirmed faults, and rerun applicable local checks. Preserve supported schema versions and permission enforcement. Completion requires an explained result for each recorded failure and passing targeted checks. Production deployment and unrelated runtime changes are outside this packet.

## Feedback loop

Run `PYTHONPATH=src:tests python -m unittest test_cli.CliTests.test_schema_command_reports_version_and_json`. It fails because actual read versions include 9 and the expected list ends at 8. The command takes approximately one second. `python -m unittest test_permission_convergence` passes all three tests in the current environment. The original historical logs were lost; the present tests are the authoritative reproduction.

## Hypotheses

1. The schema assertion predates supported version 9. The canonical reader, schema contract and v9 roundtrip should agree with the CLI.
2. The CLI advertises a version the reader cannot handle. A valid v9 decode would fail.
3. Import or installation drift selects mismatched code. Module paths and a source/private-install comparison would disagree.

## Validation and closeout

Record commands, source revisions, results and any remaining reproduction limits. Use local checks under the repository CI cost policy. Keep the main checkout untouched.

## Diagnosis evidence

The reader classifies schema9 native intents, the canonical schema document specifies core9, and all five native-event tests pass. Only the CLI expected-version list was stale. The unchanged schema command, record suite and event suite now pass 30 tests after adding 9 to the explicit expected list. All three permission-convergence tests pass in 37 seconds without permission changes.

The first broad run used an excessively long isolated TMPDIR and failed Unix-domain socket binding before exercising delivery. A single delivery test passed under normal paths, failed under that isolated environment with AF_UNIX path too long, and passed when only TMPDIR was shortened. That invalid discovery run was interrupted and retained separately. The corrected broad run uses short private paths and retains logs under the user-scoped qualification directory.

The corrected broad run found a connector acceptance admission failure. The 0.12-second single-test reproduction raised ModuleNotFoundError for optional httpx2 before its exclusive receipt guard. Ranked alternatives were a missing development dependency, an incorrect import name, and eager optional imports before admission. Moving the existing optional HTTP/MCP imports after exclusive reservation restored the required FileExistsError and preserved receipt bytes without adding dependencies or changing APIs. The same public-script test passes in 0.23 seconds. Live connector execution is outside this validation.

## Isolated time dependency

CI and the documented unit command explicitly disable installed user clock configuration. Broad discovery exposed positive-path fixtures that still depended on qualified host time, including cross-process background jobs. Production correctly holds these paths without authority. A test-only HTTPS StableTime fixture now supplies explicit synthetic service observations through the unchanged supported client, with a temporary CA, bearer credential, shared counter epoch and deterministic cleanup. The runner also isolates registry and mailbox discovery. Explicit clock disabling and rejected authentication remain testable. No application fallback or counter bridge was added.

The fixture reuses the existing native-clock contract payload. Parent/child counter observations, wrong-token refusal and explicit-unavailability checks pass. The runner passes 109 targeted tests across scheduling CLI, reply wakes, publication, background jobs and controller defaults; 15 fixture/monitor checks include unavailable-time guards. Reply-wake and publication fixtures also pin their own domain clocks, following the existing signal-store test pattern. Full discovery is rerun through this supported test runner with the workflow MCP extra installed. Earlier diagnostic runs are retained with environment and interruption details.

## Permission restart and Windows capability diagnosis

The permission expiry test fails all 18 positive approval subcases under a private HOME, while passing under the operator HOME. Ranked hypotheses were lost clock configuration, lost policy binding and changed native identity. CommandRunner dispatches permission commands in a second child process, beyond the Python mock, while the fixture removed the supported clock configuration. The operator service masked this dependency. The test now supplies one explicit synthetic StableTime service anchored to its reference UTC through every subprocess. The original private-HOME permission and local-controller selection passes five tests with one unsupported-Windows skip in 30 seconds. Production permission logic is unchanged.

PowerShell diagnostics reproduce Exec format error in 0.012 seconds before application execution. Ranked alternatives were unavailable interop, damaged executable and generated-script failure. An actual harmless startup probe confirms unavailable executable support despite the mounted file. Windows-only checks now probe startup and skip explicitly on unsupported hosts. The local-controller test separates Linux API/MCP assertions from Windows roundtrip coverage, and always cleans up its server on failure. Windows behavior remains unqualified on this host.

## Broad discovery reconciliation

The first complete synthetic-clock run executed 3,046 tests in 2,064.901 seconds, with 18 permission subcase failures, six errors and 13 skips. Five errors were unsupported PowerShell execution. The remaining error was an optional psycopg import before a PostgreSQL test's existing disposable-database gate. The single-module reproduction failed immediately; moving driver imports into the gated test and cleanup methods restores the intended skip without hiding missing dependencies when explicitly configured. Python 3.11 affected clock, permission and controller checks pass eight tests with two Windows skips. Undefined-name lint and policy wiring are checked locally. A final complete run on the repaired source remains required.

## Remaining revocation test timing race

The repaired-source comprehensive run at 47c1a6d5 executed 3,044 tests in 1,142.216 seconds, with one failure and 16 skips. All previously identified failures were resolved. The remaining cancellation-revocation assertion expected completed but observed timed_out. Its focused reproduction failed in 6.304 seconds. Ranked hypotheses were fixture budget exhaustion during supervisor suspension, effective revoked cancellation, and synthetic clock discontinuity. Removing only the worker's artificial sleep passed; retained job observations showed ordinary completion and production checks enforce the running deadline before checking child exit. This is a timing-sensitive fixture, not permission bypass. The first failure remains retained.

The fixture now uses explicit worker-ready, cancellation-refused and release signals instead of assuming a sleep overlaps cancellation. Its job budget is five seconds to accommodate the control handshake; production budgets and the independent wall-bound enforcement test are unchanged. It asserts permission_deny in the durable refusal before releasing the worker. An initial new assertion used permission_denied and was corrected to the observed public code. The complete 13-test background-job module passes in 4.541 seconds; the repaired test passes under Python 3.11 in 0.303 seconds. Another comprehensive run on this repair is required before closeout.

## Final validation

Comprehensive command: `PYTHONPATH=src:tests python tests/run_unit_tests.py discover -s tests -v`, Python 3.12, dev and MCP extras, isolated HOME/XDG state, short private TMPDIR, test-only authenticated HTTPS StableTime observations. Source 1952737a89450b89bf84465cfbf6538afdf2b2fa. Exit 0, 3,044 tests, 1,123.413 seconds, 16 skips. This is a new run following the synchronization repair, not a retry treated as erasure; the two preceding comprehensive failures and focused first failures remain retained. Raw logs and result receipts are user-scoped qualification artifacts rather than Git content.

Python 3.11 affected clock/permission/controller selection passed eight tests with two Windows skips; the final revocation fixture also passed separately. Python 3.12 background-jobs selection passed all 13 tests including independent wall-bound enforcement. Undefined-name lint (`python -m ruff check --select F821,F822,F823 src scripts tests .codex/hooks`), policy wiring (`python scripts/check_policy_wiring.py`) and whitespace validation (`git diff --check`) pass locally. Final documentation-only closeout follows the tested source.

Hosted CI was skipped under operator policy. This local comprehensive run uses WSL and synthetic unit-clock observations; Windows interop, disposable PostgreSQL and opt-in installed/provider acceptance are excluded by their environment gates. No installed runtime change is claimed. Supported schemas, production permission checks and production time authority remain unchanged. The sole non-test script change reserves an acceptance receipt before optional network imports.

The task checkout is released after clean status and verified remote custody; other worktrees remain with their owners. The plan, ROADMAP and RUNBOOK preserve the diagnosis. Graphiti closeout disposition is unavailable because atlas discovery did not qualify this project's routing; the service itself responded successfully.
