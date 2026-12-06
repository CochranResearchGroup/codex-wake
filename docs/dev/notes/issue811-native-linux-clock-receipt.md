# Issue 811 native Linux measurement repair

Bounded subtask of the release-lifecycle integration at source
`6b9e816c4e816d94166dfa830a5138419fc5b83b`; no version, package, installation,
publication, reboot, service, or WindowsVM change is included.

The public `measurements.utc_bounds()` seam previously raised
`stable_time_configuration_required` on native Linux without configuration,
even when `native_clock.snapshot()` had qualified adjtimex UTC. The public
`deadline()` seam also required authenticated Windows host-counter evidence.

Native Linux now consumes its existing synchronized adjtimex UTC bounds and
separate Linux CLOCK_BOOTTIME nanoseconds with the Linux boot UUID. BOOTTIME
includes suspend. Elapsed bounds retain the existing conservative 5000 ppm
rate envelope and nanosecond quantization; comparisons require the same native
counter domain, boot UUID, and frequency, and reject rollback. Native evidence
is explicitly `linux:boottime`, never authenticated Windows StableTime.
Unsynchronized/unavailable UTC permits native counter-only deadlines but still
refuses UTC-dependent operations. UTC is never derived from BOOTTIME.
Explicit StableTime configuration retains authority on every platform, including
an explicitly empty configuration. WSL detection and StableTime requirements
are unchanged; there is no WSL guest-clock fallback, host bridge or daemon.

## Focused validation

- Red: `PYTHONPATH=src python -m unittest tests.test_measurements.MeasurementsTests.test_native_linux_public_utc_and_deadline_use_kernel_evidence`
  failed at public UTC bounds with `stable_time_configuration_required`.
- Red: `PYTHONPATH=src python -m unittest tests.test_measurements.MeasurementsTests.test_native_unsynchronized_utc_still_supports_elapsed_only`
  failed at public deadline with `stable_time_counter_unqualified`.
- Green: `PYTHONPATH=src python -m unittest tests.test_measurements tests.test_linux_clock tests.test_native_clock`
  passed 24 tests. The native-provider public-interface case is explicitly
  hermetic; the runner is WSL, not native Linux acceptance.
- Green: `PYTHONPATH=src /home/ecochran76/.local/state/codex-wake/qualification/808-resume-20261206/venv/bin/python -m unittest tests.test_measurements tests.test_linux_clock tests.test_native_clock tests.test_controller_auth tests.test_controller_runtime`
  passed 47 tests in 24.834s using existing declared runtime dependencies.
- Initial system-Python broader run had 43 passes and two import errors from
  missing websockets, not assertion failures. The dependency-complete run above
  supersedes that environment limitation; initial evidence remains recorded.
- Pinned Ruff 0.14.2 `--select F821,F822,F823` passed on both source and test files;
  `git diff --check` passed. No hosted CI was started.

## Native source probe

A bounded authorized SSH `python3 -B -` stdin probe compiled the three current
clock modules in memory on Bastion. It performed only kernel/proc clock reads;
no remote files, configuration, installation or services were changed. This is
source execution, not installed-package, OAuth service or reboot acceptance.
Real host: Linux 7.0.0-44-generic x86_64, glibc 2.39; native Linux detected,
no StableTime configuration. Public snapshot returned native adjtimex UTC and
linux:boottime counter; public UTC bounds succeeded; deadline(10) remaining was
9.999698420100502 seconds. Source SHA256:

- linux_clock.py: `66b87ff5c0e0e8c3dc93913b0204db0ab392a2699b84dea36277cfbe1d46cd69`
- measurements.py: `7644048fcf248dcb504d3cfb841c2d1050ec4069023fcd27cc8c8a39ccdbe5c6`
- native_clock.py unchanged: `612f6a586c83ba6b76f2bb11eccbaa1a90234620b8906bda70a08c698c8f8c32`

No unsynchronized-clock manipulation, suspend or reboot was performed. Those
continuity failures are covered hermetically, not claimed as live acceptance.
Memory disposition: forbidden; the delegated task explicitly prohibits memory writes.
