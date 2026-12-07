# Plan 0271 | Standalone Wake release lifecycle

State: OPEN
Spec: https://github.com/CochranResearchGroup/codex-wake/issues/804
Integration branch: feat/spec804-wake-release-lifecycle
Base: 5f70b32bb5c0ec67d368b8638b4e98e5c2d38f5a
Previous allocation: checkpointed before its three-hour ceiling.
Prior 11pm allocation superseded by explicit renewed diagnosis without a time limit.
Current action: operator authorized PR review, merge and deployment on 2026-12-06.

Wake owns standalone lifecycle operations. Fleet can invoke the same
operations. ADR 0011 records the accepted packaging and update decisions.

| Issue | Blocked by | Owner | State |
| --- | --- | --- | --- |
| #805 Signed release set | None | Primary | Validated and closed |
| #806 Linux installation | #805 | Primary | Validated and closed |
| #807 Windows spoke | #806 | windows807 | Validated and closed |
| #808 WSL spoke | #806 | wsl808 | Distro recovery validated; Windows reboot pending |
| #809 Standalone updater | #806 | Primary | Validated and closed |
| #810 Pilot adoption | #806, #808 | adoption810 | Source implementation; formal acceptance gated on #808 |
| #811 Cross-platform qualification | #807, #808, #809, #810 | Pending assignment | Pending |

Publish release assets under separate release authority. The implementation
and disposable tests use independent trust and artifacts. Live rollout to
the Bastion and Cooper pilot deployments requires separate approval.

Done means all seven tickets have verified acceptance and are closed, and
one two-axis review and one TDD remediation pass are recorded.

## Current State

Implementation and disposable Linux/Windows/WSL update, verification and rollback are qualified. One broad review and its TDD remediation are recorded. Current packet resolves comprehensive local-check failures, integrates current main and deploys Cooper WSL first. No-login Windows recovery and parent acceptance remain open; production installations advance one at a time.

## #805 checkpoint

The initial release-set command verifies an Ed25519 signature against
independently provided trust, then validates the paired platform artifacts
and their exact sizes and SHA-256 digests. The focused entrypoint test
accepted a signed set and refused a changed manifest or artifact. The fetch
command retrieves the exact GitHub tag and verifies its signed manifest before
requesting the selected platform's two assets. Local tests exercise the download
path with an injected transport and verify that rejected downloads leave no
destination. Production publication and retrieval, pinned runtime assets, trust
transition, and signed withdrawal remain open.

The publisher can run `codex-wake release-set sign --directory DIR
--signing-key KEY --trusted-key PUBLIC_KEY` on staged manifest and assets.
It checks every asset and matches the signer to pinned trust before
creating the detached signature. The command refuses an existing
signature. Focused local tests cover signing, tampered inputs, offline
verification, and the injected GitHub download path.

The publisher can generate the manifest with `codex-wake release-set
prepare --directory DIR --version TAG` and one `--artifact TARGET COMPONENT
FILENAME REVISION` per package. The command validates package pairs and
names, then records sizes and SHA-256 digests from the staged files.
The focused entrypoint test exercises prepare, sign, and offline verify
as a single flow.

The release-set CLI can sign and verify key transitions. The existing
pin verifies a domain-specific signature over the exact successor's raw
Ed25519 public key. The verifier exports the verified successor to a new
PEM path. A focused test rejects a substituted successor, an unrelated
current pin, and an existing export destination. Production transition
publication and lifecycle activation still require qualification.

`release-set sign-withdrawal` issues a detached signature bound to the
exact release version. `release-set verify-withdrawal` verifies it with
the pinned key and reports a withdrawn result. The local test rejects
the same signature for a different version and under a different pin.
Publication and enforcement during update selection remain open.

`release-set verify-published-assets --version TAG --directory DIR
--trusted-key PUBLIC_KEY` checks every remotely retrievable artifact
against locally signed metadata before the publisher makes the metadata
available. The check needs no local copies of the packages. Local
validation uses injected transport and rejects a wrong digest even in the
last advertised platform. The actual publication path remains unqualified.

Built a local candidate wheel from source archive `9fd8fc39` using
Python 3.12 and `pip wheel --no-deps`. Installed the wheel with its
`release` extra in a fresh temporary virtual environment. The installed
`codex-wake release-set --help` and all four release-set tests passed
without the source tree on the import path. Development wheel
`codex_wake-0.22.0.dev44-py3-none-any.whl` SHA-256
`f41f63e3f84cede2550bbce19891ac72859944826dbd3863c3959dc4200cb291`.
This build proves the Python distribution path. A standalone platform
bundle and a qualified matching native Codex package are still needed.

For Linux x86_64, assembled a 15-wheel dependency bundle from the same
candidate with `pip download --only-binary=:all:`, including the
`release` and `postgres` extras. Installed in a fresh Python 3.12
environment using only that wheelhouse with `--no-index --only-binary=:all:
--find-links`. `pip check` and all four installed release-set tests passed.
This proves dependency closure for the tested Python and host. Standalone
acceptance still requires bundling the runtime and service definitions, plus
the paired modified Codex artifact.

Relocation check used Astral's CPython 3.12.16 Linux x86_64
`install_only_stripped` archive from release `20261201`, with SHA-256
`9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617`
verified against upstream GitHub asset metadata. Installed the candidate
from the offline wheelhouse into the supplied runtime, moved the tree,
and ran Wake through the relocated Python using `-I`. The relocated
runtime passed `pip check`, the CLI help check, and all four release-set
tests with a clean environment. Service registration, the final
distributable archive and native Codex qualification remain open.

`scripts/build_linux_release_bundle.sh` now assembles an offline install
of the Wake package into a digest-checked Linux Python runtime, adds
relocatable CLI, daemon, and MCP launchers, and writes a new archive.
The Linux x86_64 development archive had SHA-256
`aa11dd85c30f00619feb6ff802b2eb6876109df4ba1d6eb3db9c64eaf2603328`.
After extraction into a different directory, all three launchers returned
help and all four release-set tests passed with no source tree on the
import path. Native service definitions and the paired Codex artifact
still need integration.

The Linux archive now includes hub and spoke user systemd units and the
MCP and PostgreSQL dependencies those roles use. The units expect binaries
under the per-user `.local/share/codex-wake/current` release alias and
separate private role configuration under `.config/codex-wake`. The
archive passed `systemd-analyze verify` after substituting the extracted
test prefix. Both role commands returned help, the external connector
imported with its MCP dependencies, the binary PostgreSQL driver loaded,
and all four release-set tests passed. No service was registered or
started by this qualification.

Started Linux x86_64 modified Codex build
`job-20261203T044027Z-31d0c83b2ab1` through the Cargo Signal CLI.
The build uses the maintained assembler, pinned Codex revision
`ca0782cfc0d8a0f2008b2f6d8eb727557e5ed664`, Rust 1.99.1,
a locked dependency resolution, the release profile, two build jobs,
and a private target directory. The installed managed mod reports the
older revision `691605707c`. The new build is running and still requires
package inventory verification and disposable runtime qualification.

The Linux bootstrap verifier authenticates a local exact-tag manifest
using the independently pinned public key, then checks the selected
platform pair using Bash, OpenSSL, jq, and coreutils before running any
bundled code. Tested against the real Wake archive paired with synthetic
Codex bytes under a disposable key. It accepted the correct signed set
and refused a different requested tag and altered artifact. Native build
verification and first production publication still need real Codex bytes.

For immutable GitHub releases, stage package assets in a draft, run
`scripts/verify_github_draft_release_assets.sh RELEASE_ID DIR PUBLIC_KEY
CODEX_WAKE_EXECUTABLE` from an authenticated independent reader, and
attach signed metadata only after the readback succeeds. Publish the
complete draft, then verify anonymous retrieval at the exact tag. GitHub
does not let a publisher add assets to an immutable release after it
goes live. The readback helper verified a simulated draft using the
installed Wake archive, rejected changed remote bytes, and rejected an
early metadata attachment. No production draft was created.

Rebuilt the Wake Linux x86_64 candidate from
`0b1a4e1192c713105251a41b3cdf8b0577395778`. Archive SHA-256 is
`06b9a5d70fe36d36ee99cdcce443f7aa952319aa1e9f98b5bb46bc86bbadb901`.
A disposable, network-disabled Ubuntu 24.04 container on image digest
`sha256:261d8cb462e9e7dba34577fd5e443220b1d9cc650157958bbab4523a5c5124e2`
confirmed that system Python was absent. Both role commands returned
help and all four release-set tests passed on the extracted bundle's
Python. This verifies the portable archive without host Python setup.

The Windows assembler built a native AMD64 Wake package offline using
Astral CPython 3.12.16 from release `20261201`, digest
`952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97`.
Native pip found the Windows-only `pywin32` dependency missing from the
cross-resolved wheelhouse. After adding it, the archive built and
`pip check` and the relocated launcher passed. Native tests on the
extracted package exposed that WSL UNC shares cannot create hard links.
Using Windows rename for exclusive metadata creation passed all four
release-set tests on that share with the patched module. Rebuild the
archive to incorporate that fix. Starting the Windows spoke CLI still
fails on the existing POSIX-only `fcntl` import in managed inventory.

The Windows spoke CLI now loads from the extracted package with the
source fix applied. Shared exceptions moved to a portable module so the
spoke does not import the POSIX-only inventory store for its exception
type. The ten Linux managed-inventory tests passed. The network test
selection passed its one available test and skipped four PostgreSQL
integration cases. A rebuilt Windows archive and native service
registration and delivery still need verification.

Rebuilt the shared Wake wheel from `f16c9ba12e485bda6fcdfab19b8cff83524f5b28`
with SHA-256 `4389277a86282e89c9794ea26d8cd0da4284fc28d787d939ccc33a2551b832da`.
The refreshed Linux archive digest is
`8395c97a1e8443e2f9505aea957d404d14f706c7433956620210d18edf543e47`.
The same offline Ubuntu container passed both role command checks and all
four release-set tests with the new archive. The native Windows assembly
from the same wheel was still running in process session `24356`.

Exercised both GitHub read paths with the existing public `v0.20.0`
`SHA256SUMS` asset. Authenticated asset API byte retrieval returned the
same SHA-256 as GitHub's declared digest and the anonymous exact-tag
download through Wake's redirect handler
(`bda89c8acf4a7cbf304514bb9cc1837368f2442a9a6bd0f86911b4841b09fe25`).
This confirms both transport paths against this repository. Draft
readback of the new release and its publication remain pending.

The rebuilt Windows AMD64 archive from `f16c9ba1` has SHA-256
`eaedc05a8cf98b297dcc8d04cf555be21d86621292276d33e7fc3261f49c1129`.
The unmodified archive passed native Windows `pip check`, the spoke CLI
help check, and all four release-set tests after extraction to a new
directory. The native Windows service behavior remains unverified.
The paired Linux package qualification is set to run against the
finished archive only after Cargo Signal reports a successful build,
using a disposable signing key and a network-disabled container.

Ran the five existing `test_wake_network*.py` cases against disposable
PostgreSQL 17 on a dynamically assigned loopback port. Image digest
`sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9`.
All passed, including scoped discovery, one-use management, TLS message
custody and replay, and backup reconciliation. The test container was
stopped by its cleanup trap.

The Linux bootstrap verifier accepts `--fetch` for a first install
without system Python. It requests the exact tag's manifest and
signature over HTTPS, validates the pinned signature, retrieves only
the two host packages, and moves the verified staging directory into
place. Simulated transport confirmed online-to-offline verification,
no package requests after a rejected signature, and no destination
after a failed artifact check. Production exact-tag bootstrap remains
pending publication.

For an immutable release, publish the signed withdrawal as
`wake-withdrawal.sig` under its companion `withdrawal-<exact-tag>` tag.
`release-set fetch-withdrawal` verifies the signature with the local pin
and saves it for offline readback. The focused test covers the exact
download path, offline verification of the retrieved signature, and
refusal under the wrong pin without writing a receipt. No production
withdrawal has been published. Update selection still needs to consume
this command's result.

A key transition uses a companion `key-transition-<fingerprint>` tag,
where the fingerprint hashes the pinned key's raw Ed25519 public bytes.
`release-set fetch-transition` retrieves the successor PEM and detached
signature from that tag, verifies the transition against the original
pin, and exports a new PEM path. The focused test verified the download
path and rejected a substituted successor before export. Production key
provisioning and publication remain pending.

The Linux development candidate from
`3772decf8d42bf940e12fe223de3f111f8edbf34` includes the online withdrawal
and key-transition commands. The wheel digest is
`aedc2f855fb5c6c0c69273f532b84abd291ff50f12327eb5156e851bbfc60175`
and the Linux archive digest is
`303010f4ce164c8007fa888fd0cf07ef407af7d93dc27c23e1855d5e28bfa4aa`.
Offline Ubuntu verification passed both role command checks and all four
release-set tests on this exact archive. Paired verification is queued
against this candidate and the original pinned native build job. The
prior verifier was stopped before it could run. The native compile
continued under the same job ID.

GitHub settings readback at API version `2026-03-10` reports
`enabled=false` and `enforced_by_owner=false` for repository release
immutability. The organization reports `enforced_repositories=none`.
The permission to enable repository-level immutability was requested
separately. Before publishing, verify the setting is enabled. After
publication, verify the exact release's `immutable` property and asset
digests in addition to anonymous package readback.

`scripts/verify_github_published_release_set.sh DIR PUBLIC_KEY CODEX_WAKE_EXECUTABLE`
checks that the exact tag is published and immutable, exercises the
anonymous fetch path for every advertised target, and compares the
retrieved signed metadata to the publisher's approved copy. The
simulated readback accepted the immutable record and refused a mutable
one. Run it against the first published signed set before closing #805.

Native Windows Codex build preflight found Visual Studio 18.4 with the
AMD64 MSVC linker and Git. Installed Rust 1.99.1 under temporary
`RUSTUP_HOME` and `CARGO_HOME` using a digest-checked Rustup 1.29.1
installer with PATH changes disabled. The exact
`x86_64-pc-windows-msvc` toolchain compiled, linked, and ran a minimal
native binary. Windows modified Codex package assembly and qualification
remain open.

Started native Windows AMD64 modified Codex build
`job-20261203T053358Z-94f72ecd96cd` on the same
`ca0782cfc0d8a0f2008b2f6d8eb727557e5ed664` revision. It uses the source
archive in a private NTFS directory, Visual Studio's AMD64 developer
environment, Rust 1.99.1, a locked metadata preflight, and the maintained
release-profile assembler with two jobs. Recheck the source lockfile
digest after compilation. Cargo Signal confirmed dependency resolution
was active. The original Linux job continues independently.

Rebuilt the Windows AMD64 archive from the same `3772decf` wheel as the
current Linux candidate. Archive digest
`de72732af47f14caf7652cd42d92e2b370ea3c050828e2ccc6c0a69a762ea261`.
The extracted archive passed native Windows `pip check`, the spoke
command check, and all four release-set tests. This includes withdrawal
and key-transition retrieval through the test transport. Pairing with
the native Windows Codex artifact remains pending.

Windows paired verification is queued against the current Wake archive
and the native Windows Codex build job. It checks the lockfile digest
after successful compilation, verifies the exact package pair with a
disposable key and the bundled Windows Wake verifier, inventories the
packaged executables and resources, then initializes the packaged app
server over stdio and lists threads in an isolated empty home. The
qualification is pending and submits no model turn.

The first Windows Codex build failed before compilation because the
pinned V8 checkout exceeded the Windows path length while updating
`third_party/libc++/src`. Direct WSL-to-cmd retry
`job-20261203T053934Z-d2af302b0f96` failed at the interop socket before
starting a Windows build. Native process and drive readback found no
orphan or temporary mapping. PowerShell-mediated retry
`job-20261203T054027Z-637d66e87772` uses a temporary short drive mapping
and process-local Git long paths with the original source and lock.
The retry is running and paired qualification is queued for this job.

Linux build `job-20261203T044027Z-31d0c83b2ab1` reached its two-hour
process limit while the final CLI and exec-server binaries were still
compiling. Cargo Signal recorded a timeout, the original compiler
processes were gone, and no package archive existed. The bwrap and
code-mode host binaries had completed. Resumed from the same target
directory under `job-20261203T064026Z-6443b3c654bd` with the pinned inputs
and a time limit within the allocation. Paired verification is queued
for the resumed job. The Windows build continues independently.

## Allocation checkpoint

Both remaining build attempts reached their limits without emitting
a modified Codex archive. The Linux resume was still compiling and
reused a portion of the prior target. The Windows short-path retry
cleared the V8 checkout and reached the code-mode host build. On
Windows, WSL timeout left the isolated native compiler tree alive.
Verified the exact temporary build owner, stopped that tree, and
confirmed there were no remaining owned processes or drive mappings.
Both verification runners exited without starting package acceptance.
The signed release ticket remains open and the remaining tickets are
still dependency-blocked. Preserve both build caches and resume only
after the next allocation. Publication still needs the approved signer,
authorization to publish, and a decision on repository immutability.

## Local release candidate verified

Linux and Windows modified Codex archives from `ca0782cfc0` completed
and passed local paired verification against Wake `3772decf`. Linux
verified an owned Unix socket after resolving the app-server alias.
Windows verified the archive signature and digests, unpacked the shipped
executables, and initialized the app server over stdio with an empty
isolated thread list. The first Windows verification attempt encountered
a WSL interop timeout. A single native PowerShell invocation completed
the same check. A combined four-asset manifest passed local signature
and digest verification with a disposable key. The production staging
directory remains unsigned. #805 still needs an approved signer,
authorization to publish, and repository release immutability before
remote readback and tracker closure.

## Immutable prerelease published

GitHub release `v0.22.0.dev44` (ID 470502067) is immutable. Independent draft readback verified all four archives before attachment of the signed metadata. Anonymous readback verified both platform pairs after publication, and Linux bootstrap passed online and offline checks. The published public key matched the independently recorded fingerprint on #805. All four focused release-set tests passed, including transition and withdrawal handling with controlled transport. GitHub #805 is closed. #806 is now ready.

## Linux installation staging

`scripts/install_linux_release_set.sh [--fetch] RELEASE_DIRECTORY PUBLIC_KEY TAG`
stages signed Wake and modified Codex together in the service owner's
versioned release directory. It uses the native Linux bootstrap, verifies
the copied inputs again before extraction, and leaves the active version
untouched. Tested the published Linux pair in a temporary home. The
bundled Wake CLI and Codex 0.171.0 started, and duplicate staging was
refused without selecting a version. Role configuration, prerequisites,
service registration, and running identity and health checks remain open.

The Linux role configurator selects an already staged release, validates
the supplied role configuration using the bundled runtime, copies it into
the owner's private configuration directory, and registers the shipped
systemd user unit. It refuses replacing an existing role configuration
or switching an existing installation to a different release. Syntax
validation passed. Service registration and prerequisite and running
health acceptance still need execution before #806 closure.

Added a prerequisite command for a staged Linux hub or spoke. It connects
to the role's configured PostgreSQL database using the bundled driver
and checks the local Tailscale backend. Script syntax and the bundled
PostgreSQL driver import passed. The command still requires acceptance
against disposable role configuration and services.

Added a running identity verifier for the selected Linux role. It checks
systemd active state, its main PID, the selected release alias, the
process executable, role arguments, and runtime digest. Syntax validation
passed. A running identity receipt is separate from PostgreSQL/Tailscale
readiness and application delivery acceptance. Disposable service
execution remains required for #806.

Disposable systemd acceptance now starts the installed hub under UID
1106 with its own PostgreSQL database. Corrected the fixture host and
environment to the controller owner's native identity. The hub returned
the configured OAuth resource metadata and denied anonymous MCP with
HTTP 401 when requested with the configured Host header. The service
identity verifier confirmed the selected packaged runtime after endpoint
startup. Spoke startup, Tailscale prerequisite acceptance, and boot
recovery remain pending.

Restarted only the disposable systemd container. The hub metadata
endpoint recovered before any subsequent user-context command.
PostgreSQL and the lingered user manager were active, and the service
process ran as UID 1106 from the selected release. The running identity
verifier then passed again. This is container boot recovery evidence;
spoke and Tailscale acceptance remain open.

Aligned spoke registration validation with the installed worker's required
root and bindings fields and allowed CA reference. Registration checks
the private configuration and journal root, the binding object shape,
and the existing HTTPS transport constructor before writing the unit.
Syntax validation passed. End-to-end spoke startup remains pending.

Installed and registered the spoke with a separate PostgreSQL owner
database and private journal. Systemd started the shipped worker as
UID 1106 and the running identity check passed. With the intentionally
unavailable test peer endpoint, the worker remained running and reported
network_attention with network_unavailable rather than claiming ready.
A connected peer and Tailscale acceptance remain required for #806.

Connected the installed spoke to the installed hub through an isolated
nginx TLS listener with a disposable CA and enrolled peer credential.
Transport reached the hub, but directory publication reports
trusted_time_unavailable. The disposable container shares the WSL kernel,
so native Linux clock qualification needs investigation before declaring
connected service health. The worker remains running with explicit
network_attention.

Registered the disposable StableTime transport relay as a container
system service and restarted the container. Both shipped Wake user
services started with new PIDs and passed runtime identity verification.
The new spoke PID reported ready after startup. A subsequent poll also
reported a transient network_request_refused, so sustained connected
health and Tailscale prerequisite acceptance remain open. Container
journals share the host boot ID; acceptance must identify new PIDs or
service invocation IDs rather than relying on journalctl -b alone.

Correlated the refused peer request with nginx upstream connection
refusal while the hub was starting. Subsequent directory PUT and message
pull requests repeatedly returned HTTP 200. An explicit installed spoke
tick returned ready with no failures, and the original service PID
remained active under the expected runtime. Connected recovery is
verified; Tailscale prerequisite acceptance remains pending.

Corrected prerequisite selection to match ADR 0011's conditional
Tailscale requirement. Operators select it with --require-tailscale.
Both disposable roles passed real PostgreSQL connectivity checks without
Tailscale selected. Selecting Tailscale on the container with no client
correctly failed. The missing-client diagnostic now identifies the
prerequisite directly. A positive Tailscale client check remains unrun.

## Linux installation acceptance

At a1e1c5e6 the exact published Linux pair installed without build tools
in the disposable Ubuntu systemd container 2167aa2db027. Both enabled
user services recovered without a user login after container restart.
Final identity checks identify hub PID165 and spoke PID166, both runtime
SHA256 4a1fe4df3f608f79f79d2f18693ba4440eca4998cf9806b480e48c84a6fc5b6d.
Hub OAuth resource metadata matches its configured issuer; anonymous MCP
returned 401. Final installed spoke tick returned ready and no failures.
Both role PostgreSQL checks passed. Conditional Tailscale selection
correctly fails with an explicit missing-client diagnostic in the container;
the existing host client separately returned BackendState Running. No new
Tailscale enrollment or live host changes were performed. Container boot
shares the WSL kernel; native hardware reboot qualification belongs to #811.
The operator guide documents prerequisites, offline/online installation,
role registration, linger and separate identity/application checks.
Bash syntax and git diff --check passed. #806 is validated and unlocks
#807, #808 and #809. Primary retains #809; Windows and WSL workers own
disjoint scripts and validation. No broad review has run yet.

## Parallel installer and updater checkpoint

#806 closed with comment 7443279678. Windows worker windows807 owns
feat/issue807-windows-install from77b2b3ab. WSL worker wsl808 pushed
f35d29c803d21799cb876897e1ddea330eb1cd3b from77b2b3ab; integration pending.
The WSL implementation parses natively, but disposable wsl-test times out
with Wsl/Service/WSAETIMEDOUT and task CIM is unavailable. No host reboot
or working distribution restart is authorized or attempted. #808 remains open.

#809 now has a portable lifecycle command, signed staging, durable attempt
reconciliation, complete-pair rollback and failed-version holds, maintenance
and Fleet policy, manual/daily checks with jitter, native systemd adapter,
and request/tick admission draining. Automatic application defaults off.
Linux bundles now carry lifecycle tools, units/timer and compatibility
metadata. Tests at the public lifecycle seam cover opt-in, in-flight hold,
failed activation rollback, exact retry, restart reconciliation, and running
local-health failure rollback. Three focused tests pass. Ten external OAuth
connector tests pass with admission middleware. Four release-set tests pass.
Undefined-name checks and shell syntax pass. Native installed updater
qualification remains required before #809 closure. These are implementation
checks, not the final broad review or its single remediation pass.

## Native updater and installer runtime evidence

Linux controlled package source2a2d1b736f8ba92f3f9b786839e5f60e3a824bee
produced Wake archive SHA256ce8d315fbcd51aa1ddf54af689e1c727f9cd0db366909ac041062f35c88a44d2,
paired with the existing Codex archive e1a657cb4ba2a5db8def4d59be0f97737e0bfb88475d0bf47b7b195593dbf48e.
Synthetic local tags v809.base1/candidate1/failed1 use a disposable signing
key, never production publication. Installer/updater comparison exposed
six group-write mode differences in Codex builder output; bootstrap now
normalizes them consistently with tar's data filter. A first test-key
copy lacked read permission; corrected only the public fixture files.

The installed native systemd adapter upgraded base1 to candidate1 and
connected verification returned verified/peer ready, receipt
eefba7f5fe1c48dabe92a5eda2f40e56. Deliberately broken failed1 returned
rolled_back to candidate1, receipt ff58728d1a644c43ab9d179deb5b3081.
Retry without that receipt returned failed_release_held. A deliberate
SIGKILL of updater unit wake809-interrupt during switching left attempt
d7974b73e8d5410b938a52b102762eeb durable. The stable external runner
reconciled through the retained preceding package and restored candidate1,
receipt385267bdc4f449bfa4ea2b3e8bcb362c. Stable startup/maintenance
entrypoints now live outside current selection; scheduled check registration
and final coherent-package rerun remain before #809 closure. Four focused
lifecycle tests pass, including Fleet/windows and preserved rollback ancestry.

Windows807 native candidate-qualified install/start/health/restart, signature
rejection and remote Linux configuration passed. Its final native process
census is zero task-owned workers and no scoped task. Source fixes and
Job Object ownership are integrated at30272f08. Its evidence receipt is
pending integration. Production coherent-package publication remains #811.
WSL direct service and connected tick now pass after a targeted disposable
wsl-test restart; native S4U startup exposes a user-profile/distro discovery
gate. No physical Windows reboot or changes to working distributions occurred.

## Integrated qualification checkpoint

#807 closed with acceptance comment7443849307; source and native receipt
are integrated. Worker checkout removed after clean-state and exact remote
bf21871d96066a9ad1d528dade4db69577f12f75 custody checks. #808's corrected
S4U runner passes real distro loss/recovery with new service PID373, invocation
53734c9e361d4ea294804993cb3a6289 and connected ready. Source receipt
docs/dev/evidence/plan0271/wsl808-qualification.json is integrated. The quoted
WSL argument failure reproduced without S4U or Job assignment; corrected safe
unquoted tokens resolved it. No missing-profile limitation is asserted. Worker
checkout removed after clean-state and exact remoteed654d2c custody checks.
The native WSL fixture remains ready for its remaining full Windows reboot
gate. Existing regularizer-test VM availability was asked; ownership is unknown
and no guest entry or VM mutation is authorized from silence.

#809's native timer and startup units run the stable external entrypoint.
Initial policy enables checks and disables application. A concurrent manual
stage correctly refused while the timer owned the lifecycle lock; it succeeded
after the check ended. The real signed-source check rejected the intentionally
unmatched public signing key without activation. Auto-check error receipts now
retain the discovered tag (focused red/green proof). Real three-database HTTPS
message custody/reply/idempotency regression passed with no skipped test.

Approved successful retries clear the failed-version hold; rollback ancestry
survives failed newer candidates. A held rollback target requires explicit
reconcile --retry-receipt and remains pending otherwise. Focused red/green
covers both cases. Candidate spoke preflight now invokes the candidate's own
non-mutating validate command rather than assuming its settings contract. The
public entrypoint test proves validation creates no journals and connects to no
database. Final native qualification is underway; no broad review has run.

Native Windows updater work is delegated to worker windows807 under #809,
branch feat/issue809-windows-updater from ad483859. It owns the new Windows
adapter/runner/configuration and packaging entries, plus only the shared
constructor routing branch. Primary freezes that shared file until integration
and continues Linux native acceptance. The worker budget is45 minutes inside
the unchanged three-hour allocation; no nested agents, production effects or
host/VM reboot. S4U/Limited own-task control must be qualified in its actual
context, without changing global WMI or task policy.

## Linux updater accepted component

Native Linux candidate source ad483859d2d6aa54b86eae0c9d4625fd7836810a
passed full source-to-package comparison for389 Python modules. The complete
Wake archive SHA2561839d6aac3b1e0a6dde06a927bb0bf37a0a745ec529d0054f9b25a5019d51b9a
and reused Codex archive are recorded in
docs/dev/evidence/plan0271/linux809-qualification.json. Upgrade, connected
health, explicit rollback, failed local health, held rollback targets, explicit
receipt-bound recovery, preflight refusal and genuine service-start failure
rollback passed against native systemd services. After deliberately killing
the updater during attempt e94af1aad8dc4d37a926cb481fd51b5e, restarting only
the disposable container automatically restored base4, cleared the attempt,
and exposed correct hub metadata before any service-user command. The startup
unit's own journal contains recovery receipt2e05d70bf3a0436680831b28bc6c3f5a
and connected ready verification. Its source check retained the discovered
public tag and correctly rejected unmatched disposable trust. Policy is back
to automatic_apply=false. No working host or Bastion reboot occurred.

Six obsolete expanded test releases were removed only after independent signed
restore-set verification and a saved original lifecycle state. Active rollback
ancestry, all receipts, archives, PostgreSQL/journals and build caches remain.
The selected copies accounted for4.0GiB; final filesystem readback had15.5GiB
available and99.55percent usage. Net filesystem change includes concurrent
activity; it is not all attributed to this cleanup. User-scoped recovery
receipt: ~/.local/state/disk-space-recovery/wake809-vrwiuvtx/.

Windows809 worker code is integrated from b6e783c4 as bac1178b. It proved
limited-context observation and isolated the persistent wrapper conhost that
caused a safe pre-effect hold. The corrected adapter permits only that exact
system child; other managed work still holds. The bounded worker stopped
without activation and left zero809 tasks/processes. Primary staged corrected
D, configured C and re-proved limited verification, then began one bounded
C-to-D/manual and D-to-C acceptance attempt. #809 remains IN_PROGRESS until
that evidence resolves; no broad review or final remediation has run.

## Allocation checkpoint | 2026-12-05

Primary C-to-D native Windows attempt returned receipt
1cb137af79ee439b8f7efb85b4bcbfe1, held/request_or_delivery_in_flight. Current
C stayed selected, attempt remained null, and no service switch occurred.
This is a genuine admission-barrier hold, distinct from the corrected conhost
classification. #809 stays open: native activation/rollback is unqualified.
Recommended next slice: a bounded, qualified-time admission-drain wait, then
repeat native activation and rollback without force-idle behavior. Native
periodic Task result2/Errno13 also needs precise attribution; do not label
it a clock or permission-provider outage without evidence.

The four owned809 tasks were exported, stopped and disabled. Fresh native
census is zero owned processes; C/D artifacts, config and task definitions
remain for resumption. Shared hub/PostgreSQL and the808 canary were preserved.
Source receipt: docs/dev/evidence/plan0271/windows809-root-checkpoint.json.
All three worker checkouts were removed after exact remote custody and clean
state checks. Primary integration checkout remains owned by this goal for
unfinished809 acceptance/drain implementation; review retention on resumption.

#805 remains closed from earlier publication; this allocation closed806 and807.
#808 awaits an authorized disposable Windows reboot; regularizer-test ownership
question is unanswered. #810 and811 remain blocked by the validated dependency
graph. Broad code-review and final TDD remediation counts remain zero; run each
once after the tickets are validated/closed as requested. No paid hosted CI,
working-host deployment, Bastion reboot or VM entry occurred.

## Resumption through 11pm CST

Resumed from clean remote-equal a00bcd22. Temporary WSL scratch was lost
after an intervening host restart; committed receipts remain authoritative.
The disposable Linux container was stopped and has now been started again.
Native809 tasks remained disabled as checkpointed. Primary owns809 and
worker wsl808_resume owns read-only808 reboot-evidence reconciliation; no
new host or VM reboot is authorized. Primary retains the integration checkout
for native acceptance and will review its retention at this allocation's end.

The common updater now waits for finite in-flight admission to drain rather
than immediately bouncing every activation. The journal keeps new admission
closed during this wait; timeout uses qualified time plus a retry ceiling,
and maintenance policy is rechecked before service effects. The public
lifecycle regression first failed because the old updater cleared its attempt
immediately; after the change it proves existing work finishes while new work
is refused. This is implementation validation, not the reserved final review.

#808 resumption proves the boot-triggered S4U runner started at22:16:21Z
after Windows boot22:16:03Z and before Winlogon22:16:25Z. The WSL service
started22:16:48Z, so recovery without interactive login remains unproved.
The worker initially recommended closure, but primary rejected that broad
claim against spec804 user story3. Restored only the lost synthetic hub/PG
fixture and repinned its test CA with before-images; two later connected
ticks were ready. No808 service restart or new host reboot occurred.
Source-bound receipt: docs/dev/evidence/plan0271/wsl808-resumption.json.

Worker adoption810 owns an isolated module/CLI for the pilot adoption
implementation. Installer interfaces are available, so this source work can
advance independently; formal810 closure still depends on808 acceptance.
No live pilot changes are authorized. Primary retains809 and shared routing.

## Updater acceptance complete

#809 now satisfies its Linux acceptance criterion and has additional native
Windows evidence. E/F signed pairs at35f1cd51 upgraded and explicitly rolled
back under actual S4U/Limited tasks, with connected verification after each.
Native periodic checking rejected unmatched production trust with structured
check_rejected/result3, preserving selection; the older install2 Errno13 is
retained as unattributed history, not claimed fixed.

A targeted interruption trace found recovery could stop work if the updater
died during admission draining. Public lifecycle red/green at2bd7797b changes
that pre-effect phase to verify the unchanged baseline and reopen admission.
Native Linux SIGKILL and native Windows task termination while an admission
holder was alive both reconciled without a service restart; hub/spoke PIDs
and Windows wrapper/worker PIDs remained unchanged. Both attempts cleared.
The signed Linux resume2 and WindowsG candidates bind to2bd7797b. Receipts:
linux809-interrupted-drain.json and windows809-interrupted-drain.json, alongside
the previous full Linux failed-start/interrupted-switch/boot proof.

Adoption810 worker18ac25ea merged2bd7797b and was fast-forward integrated by
merger merge810. Root added the installed `codex-wake adoption` routing. Worker
native qualification covers synthetic copies of actual Bastion and Cooper
WSL layout shapes under UID1107. Original references/bytes and service
settings/drop-ins are preserved; failed-start reconciliation is explicit.
Root reran4 focused adoption tests and installed entrypoint help. Worker
checkout was removed after exact remote custody, native processes are zero
and its linger disabled. Formal810 closure still waits808 no-login proof.

Final broad review and final remediation counts remain zero. No new release
publication or live pilot adoption is claimed. The single final pair remains
reserved until the tickets meet their acceptance criteria.

#809 closed at2026-12-06T02:37:40Z after acceptance comment7450080484.
Root now coordinates811 qualification; peer811 owns isolated Linux peer-order
execution under new UIDs1108/1109, while root owns native Windows and coherent
packaging. Adoption810 owns its bounded installed-candidate follow-up under
retired UID1107 only. No worker may alter1106/shared test fixtures or live
pilots. Each candidate receipt distinguishes source, installation and actual
publication. Formal808/810/811 closure gates remain unchanged.

## Installed candidate immutability correction

Independent installed-artifact follow-ups found two distinct failures. The
Linux configure helper invoked its validation runtime without-B and created
unadvertised bytecode in a signed release. Prerequisite and identity helpers
had the same write behavior. All three now suppress bytecode. This is a
product correction under811, proven by the native failure delta before fix.

The primary coherent candidate assembler also retained an older cached CLI
launcher without-B, despite the maintained builder already including it.
This is a qualification assembler defect. Candidate1 and its failure receipts
remain immutable; a fresh candidate2 regenerates current platform launchers
and uses corrected helpers. No installed tree is patched or inventory rule
weakened. The fresh source wheel is reused only because Python source bytes
are unchanged; all400 modules and absence of extra Python files are audited.

WSL qualification found a second installer normalization edge: metadata copied
from Windows/DrvFS retained owner-executable bits, but lifecycle staging uses
mode600. Installer now normalizes both installed signed metadata files to600
after copying, without changing signed bytes or weakening inventory checks.
The mode700 native failure is retained; fresh helper4 acceptance must use
unchanged executable-bit source inputs, not a hidden fixture chmod workaround.
An already-running normalized-input native update completes safely and is
recorded as conditional component evidence, not full installer acceptance.

Candidate3 corrects a primary cache-based assembly omission by always shipping
the full nine maintained lifecycle helpers and auditing every native unit.
Candidate1/2 failure artifacts remain immutable. This changes packaging proof
only; unaffected peer transport/message deadline evidence remains attributed
to the exact candidate2 assets and is not promoted to a whole-release pass.

## Development release packet preparation

Prepare0.22.0.dev45 as the next unpublished development release; immutable
dev44 assets are never replaced. Package metadata and __version__ advance
together. Modified Codex remains exact sourceca0782cf/version0.171.0 and its
previously verified platform archives are reused without a Rust rebuild.
Production signing/publication and live rollout remain separate effects;
this step prepares local reviewable artifacts and candidate evidence only.
Actual published-catalog activation and no-login reboot gates remain open.

## Integrated candidate runtime results

Installed adoption810 passed both layouts and failed-start reconciliation via
the actual installed CLI, with unchanged staged inventory and zero UID1107
processes. Receipt adoption810-installed-qualification.json retains the earlier
bytecode failure and does not erase the original qualification.

Peer811 proved both native Linux hub/spoke upgrade orders, retained request
and reply IDs/deadlines and one delivery each, with real PostgreSQL and TLS.
Mixed-version OAuth/MCP reads and reversible saved-view operations passed.
Final spoke-first management had an unattributed qualified_time_unavailable
result; its completed operation was reconciled, cleanup used normal MCP, and
the failure remains a qualification gap. Twenty same-sample clock probes all
passed; they do not explain the earlier failure. The peer asset was candidate2
with missing bootstrap helpers: valid exact-asset transport proof, not a full
installable release. Receipts peer811-qualification.json and
peer811-clock-diagnosis.json preserve these limits.

WSL811 used new UID2003 in wsl-test and exact helper-complete candidate4.
Native default timer checks, default application hold, opted-in user-unit
application, connected verification, explicit rollback, interrupted draining,
failed-start restoration and receipt-bound retry passed. Windows-transferred
mode700 metadata installed as600 and matched exact lifecycle staging. The
old808 canary stayed PID303 with its original invocation/start. Final UID2003
process census is zero, units/timer disabled, linger off, shared fixtures
unchanged. A transient wsl.exe WSAETIMEDOUT was preserved and resolved by a
bounded read probe, not a distro shutdown or assumed service failure. Receipt:
wsl811-qualification.json. No-login reboot/catalog-publication gates remain.


## Final dev45 candidate preparation, December 5 continuation

User renewed execution through11pm CST (2026-12-06T05:00Z), with closeout reserve from04:50Z. Final broad code-review and final remediation remain0/0, reserved until ticket acceptance. Source eded2ece fixes a native Windows bootstrap/updater handoff: the redundant public-key copy inside release-metadata caused stage inventory mismatch; the prefix trust pin remains verified. Native supported entrypoint red exit2 and green exit0, receipt1db70c4cb61d47bea3d99e412f7f0883. Worker checkout was clean, pushed, removed and ff-integrated.

Final unpublished dev45 Linux Wake uses bfd21933, Windows Wake uses eded2ece, and exact modified Codex0.171.0 archives remain reused. Four archives and unsigned manifest are prepared; production key has not been read and no new release exists. Both candidates passed local+connected activation verification; Linux rollback+connected verification passed, Windows rollback and connected verification passed. Full prepared-asset hashes and selected63-test results are in final45-preparation.json. Corrected Windows archive fresh bootstrap/stage and final peer-order checks are running in existing disposable state. No-login reboot, published-catalog and historical management-time gaps remain explicit.


## Current main incorporated before the release freeze

Source31543d9b merges the two current-main changes (native direct-input denial and recurring observation-outage handling) without conflicts. Both Wake archives were rebuilt from its fresh version45 wheel, SHA256 f250e197c83cfe48deda833ee342e32cb304c53d14bcfabd76faa125e27bbc8a, using retained pinned runtimes/dependencies. Both modified Codex archives remain unchanged; no Rust rebuild ran. Each platform audit matches400 Python sources, no extras, and every maintained native helper/launcher. Earlier candidate archives remain immutable.

The exact current-main Linux archive passed native service activation, connected verification, rollback and connected verification under the actual installed CLI. Baseline809.resume2, timeractive and automatic_apply=false were restored. Receipt linux811-main-package.json identifies commands, first setup failure, supported signer correction and final process census. Windows current-main Limited/S4U activation/verification/rollback/verification also passed, with exact runner restoration, all four test tasks disabled and fresh owned-process census zero. The exact current-main peer replay is being completed before closeout; pending results are not passes.

Local current-main validation passed63 package/time/auth tests in22.262s and46 native delivery/recurring/permission tests in25.477s, plus pinned Ruff0.14.2, policy wiring, expiry provenance and diff checks. The first main-test invocation omitted the tests import path; its17 import/setup errors remain in the private run log. The corrected public test selection passed, without production-code changes. The existing runtime venv lacked build tools; an isolated build/setuptools/wheel tool environment produced the wheel. These are helper/setup failures, not erased product failures. Hosted PR runs47608135564 and47608341647 were cancelled under the cost policy; Python3.11 hosted matrix remains unexecuted, with local dependency-complete Python3.12 and native package checks used instead.

Draft PR822 holds the reviewable implementation. No new production signature/publication or working-host rollout has occurred. The final broad review and remediation remain0/0 until ticket closure. Earlier completebfd peer checks passed both orders with retained grants and reversible scoped MCP management; hub-only lifecycle verification explicitly reports pending while the spoke reports ready. This is not both-peer-ready proof. Historical time failures remain attributed to their earlier runs.


### Exact current-main peer result remains incomplete

The single current-main replay first encountered an explicitly expired synthetic access grant. Existing grant metadata and supported qualified UTC prove expiry; generic MCP initialize error-32603 did not establish a clock outage. The one permitted fresh normal PKCE-grant replay authenticated initialize/list_tools, then wake_environment_snapshot returned structured qualified_time_unavailable. It stopped at hub-first mixed-version management before the reply and spoke-first order; this is not a current-main peer pass. The underlying service/client/qualification reason was not exposed by retained server journals. Earlier20 healthy samples and currentlyactive relay are not causal proof. All failed queued objects and raw attempts are retained, with a fresh zero-process cleanup census and unchanged primary baseline services. See peer811-main-qualification-incomplete.json. A separately bounded read-only server-observation diagnostic is allowed until04:50Z; no further acceptance retries or production publication are authorized by these results.


### Bounded diagnosis and allocation checkpoint

The separately bounded server diagnostic completed before04:50Z:12 normal read-only MCP environment snapshots passed, recording176 same-server authenticated UTC observations and no UTC/decoder exception. The clock hold did not reproduce within that bound. This does not explain or erase the failed exact-main acceptance call, and qualification remains incomplete. Instrumentation forwarded values/exceptions unchanged, changed no signed release files and was removed with the original unit restored byte-for-byte. Fresh OS census confirms zero owned peer processes/IdP/nginx, while primary Linux baseline PIDs29050/29055, timeractive and automatic_apply=false remain. Receipt peer811-bounded-clock-diagnosis.json preserves the explicit missing-cause verdict. No additional retries follow this diagnostic bound in this allocation.

Fresh Windows readback also confirms the original808 task remains Running, wrappers4636/31288/31116 and WSLservicePID303 retain their original identities; new UID2003 has zero processes. Windows installer/updater test tasks remain disabled/processzero. The root retains only its integration checkout for actual unresolved808/810/811 work; workercheckouts are removed. Current source and evidence are pushed in draftPR822. The user11pmCST allocation is checkpointed with no production signing/publication or new reboot. Memory disposition is forbidden under the higher-priority request-only policy; a non-write receipt is kept outsideGit. Final broad review/remediation counts remain0/0 until ticket acceptance, not silently spent on partial work.


## Renewed diagnosis, December6

User explicitly renewed diagnosis with no time limit, superseding the prior11pm allocation. Work remains within811 and existing disposable state; production signing/publication, working-host installs and new reboots remain separate. Phase1 must reproduce the actual first post-upgrade MCP environment snapshot with server-side time boundary observation, not substitute later steady-state samples. Reuse existing hub/spoke users and native lifecycle; any diagnostic wrapper is excluded from native release acceptance. Start with two upgrade cycles, stop on the first qualified_time_unavailable and preserve the precise client/response/decoder reason. Do not weaken clocks or auth, and restore the original unit/zero owned peer runtime after each bounded experiment. The final broad review/remediation pair remains reserved until ticket closure.


### Diagnosis outcome: disposable Docker clock transport, not a new release decoder

The renewed diagnosis reproduced the normal MCP qualified_time_unavailable on the older baseline, then minimized it to supported clock reads with no MCP/server/upgrade. A timed clock-only probe exited2 on call226: urllib reported an SSL handshake timeout, yielding stable_time_client_transport_failed. Bypassing the Python TCP relay also reproduced a TCP connect timeout. Baseline809.resume2 and candidate315 native_clock.py are byte-identical (SHA612f6a586c83ba6b76f2bb11eccbaa1a90234620b8906bda70a08c698c8f8c32).

A simultaneous native-WSL control received360 qualified responses from the same Windows authority while Docker failed on call274. Windows service-counter evidence bounds the largest control sampling gap at0.5381s;12 valid WSL responses occur in the six host seconds after Docker's preceding successful measurement. This excludes a service-wide clock outage for that captured failure and isolates the failing Docker-to-Windows-loopback transport leg. Its internal Docker Desktop/Windows forwarding implementation cause is not established. Short100-call probes passed, so a single healthy snapshot is not a regression check.

A fixture-only alternative route retained the same HTTPS hostname/CA/credential, strict finite NTS qualification and three-second timeout: private Docker TCP47773 forwards through a temporary WSL SSH localforward to Windows127.0.0.1:47770. It passed360 verified clock reads. The ORIGINAL unwrapped native315 peer workflow then passed BOTH hub-first and spoke-first upgrades, queued delivery and correlated replies, and normal retained-grant OAuth/MCP scoped management in mixed/final versions. Hub-only lifecycle verification remains pending by its current adapter design; the spoke verifies ready. No both-peer-ready claim is made. See peer811-clock-transport-resolution.json for IDs and controls.

No product source, signed package, credential, time authority, timeout or qualification rule was changed. The regression seam is the actual network/normal MCP workflow; a fake product unit test would not cover the external forwarding failure. Failed runs remain preserved alongside the passing corrected-route run. The temporary relay/tunnel and live diagnostic scripts were removed; both private peer clock configs were restored byte-for-byte, owned peer processes are zero, and original fixture services remain. Debug evidence is retained only in the explicitly marked private diagnosis archive.

The clock transport blocker is resolved for qualification, not the whole program.808 no-login recovery,810's formal dependency and811 actual published assets remain open. Upstream main has independently advanced to fc085703 (#823 terminal restoration); integrating that newer main and preparing/qualifying its release is a separate next implementation packet, not evidence supplied by the frozen315 artifacts. Final review/remediation counts stay0/0 until ticket closure; no main merge, production signature/publication or working-host rollout occurred.


## Explicit TDD follow-up: clock-hold diagnostics

User explicitly invoked TDD after the transport diagnosis. Stable seam: public OAuthAuthority.authenticate with a normally issued token and the actual default time-client/measurement chain; only the external TLS context and HTTP open boundary are substituted. It catches a real transport timeout becoming a qualified-time hold whose underlying reason disappears from service logs; it does not simulate or claim to repair Docker Desktop forwarding. One regression first asserts the unchanged public refusal plus a sanitized service log reason. Then add the smallest production logging change. No retries, fallback time, policy relaxation, extra fixture framework or structural refactoring. Frozen315 package/native proofs do not qualify this later source change. Parent final review/remediation pair remains pending ticket closure; this is the newly requested TDD slice.

TDD outcome: observed red (missing service diagnostic), added the minimal default authentication time-guard warning, then observed green plus47 affected tests. The external exception detail remains absent from logs; public refusal is unchanged. No vocabulary, time-authority contract, retry/fallback or structural changes. See tdd-clock-hold-diagnostics.json.


## PR822 review, merge and deployment packet

Operator explicitly authorized PR review, merge and deployment. Current main fc085703 was merged into frozen review source009bb4a3; only append-only RUNBOOK and active-lane catalog conflicts required resolution, preserving both lanes. Review fixed point is fc085703ca25dcda8efde18b9d9931d2bc249f42 with git diff BASE...HEAD. Standards and Spec axes run independently once; findings require primary adjudication before merge. Focused63 lifecycle/auth/clock/spoke tests passed in20.153s; policy wiring and expiry provenance passed. Existing315 candidate evidence does not qualify the new source; fresh platform packages and native acceptance remain required. No reboot or entry into the unanswered Hyper-V VM is implied.

Single two-axis review at009bb4a3: Standards0 accepted findings; Spec1 blocking finding R822-1. Primary reproduced interrupted health-recovery drain dropping into immediate rollback while admitted work remained. One TDD remediation pass extends the existing public Lifecycle/admission regression: red reason interrupted_activation, green6 tests1.315s after introducing durable health_quiescing and repeating drain/quiescence on reconciliation. PinnedRuff0.14.2 all configured undefined-name checks passed; initial venv checker absence was tooling-only, resolved with pinneduvx. Review receipt pr822-review.json preserves adjudication, rejected Windows-log candidate and remaining acceptance gaps. No second broad review is implied by targeted fix verification.

## Current-main local validation and sequential rollout

Integrated main824/68d8aea8 restoration equality fix without changing its safeguards;16 affected tests passed30.825s. Comprehensive3070 tests initially failed10 assertions/14 errors with14 skips (1663.221s). Firstresult remains retained. CargoSignal omitted rustc onPATH, causing allrelease preparation failures; correctedPATH passed all6 affectedmodules/23tests132.964s through the same clockwrapper. MissingXDG_RUNTIME_DIR caused systemd-analyze environmentfailure; properownedruntimedir passes. Planningheaders271/272 were corrected to canonicalstate lines;4tests passed36.717s. Bursttest wronglyrequiredall100messages inone100ms poll; evidenceproved100distinctmessages acrosspolls, so existingtest nowaccumulateswithinunchanged2s latencybudget;27feed/service tests passed5.388s. PinnedRuff, policywiring, expiryprovenance anddiffchecks pass. Seepr822-local-validation.json. Originalfullsuite is not relabeledaspassing.

Operator requires ONE production installation at a time. Firsttarget existingCooperWSL Wake; retain current nativeCodex registration/profile/session state. Publish verifiedcompletepackages then activateWake onlyafter exactcandidate qualification, healthandrealmessage/wakecheck before anyotherhost. Parent808 no-loginstartup gate remainsopen; no newreboot/VMentry.
