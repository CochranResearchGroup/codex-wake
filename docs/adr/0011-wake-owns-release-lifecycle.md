# Wake owns its release lifecycle

Wake owns standalone installation, configuration, upgrade checks, and
unattended application. Fleet manages hosts and can invoke Wake lifecycle
operations on a fleet member. Standalone installations require no Fleet
enrollment. A Fleet-managed version pin or rollout window governs activation
on that installation.

Each GitHub release has one manifest pinning the Wake package and compatible
modified Codex binaries by platform. Ship these as separate downloadable
assets, with the runtime and service definitions Wake owns. Installing a
pinned release requires no source checkout, Python setup, or Rust toolchain.

First-release acceptance covers the installer, configuration tools, updater,
and spoke on native Windows, WSL, and generic Linux. Qualify the hub on
generic Linux first. Native Windows and WSL hub hosting require their own
acceptance. A Windows operator can configure a remote Linux hub.

Enable update checks by default. Unattended application is opt-in for a
release channel and maintenance window. The installer checks existing
PostgreSQL and Tailscale where required by the selected role and identifies
missing prerequisites. Normal Wake upgrades preserve their versions.

Verify the signed release manifest against a trusted key shipped with Wake,
then verify each artifact against that manifest before activation. A failed
verification preserves the running release and reports the reason.

Adjacent supported hub and spoke releases must interoperate in either
upgrade order, including with queued messages. An incompatible candidate
stays staged. Report which peer needs to upgrade first.

A failed candidate start or a failed local check of the running version,
durable state, or required dependencies triggers rollback. A temporarily
unreachable peer leaves remote verification pending. Report full network
health after peer verification succeeds.

Unattended updates must preserve the previous release's ability to read
the state it needs for rollback. A migration that breaks this guarantee
requires explicit approval and a tested backup and restore procedure.

Use each installation's native service manager and verify recovery
without an interactive login. Test explicit Windows-side startup of a
configured WSL distribution from a Windows reboot. Native Windows and
WSL are separate installations, each with one updater.

Adoption is an explicit operation. Preview detected service identities,
configuration, and state before switching service ownership. Preserve
peer identities, journals, OAuth grants, and Codex homes. Qualify
adoption against the Bastion and Cooper pilot layouts as well as clean
installs.

Operators and Fleet use the same Wake lifecycle commands to install,
configure, check, stage, apply, verify, and roll back. Machine-readable
receipts identify the requested release, running binaries, and local
and peer verification. Reconcile an interrupted attempt before
starting another.

Keep configuration and credentials outside versioned release
directories. Upgrades preserve settings and credential references.
Report new required settings before activation. Credential rotation
is a separate operation.

Build and qualify on controlled builders. Publish from an authorized
release host without paid GitHub Actions. Publish the signed manifest
after every advertised artifact passes independent retrieval. The
manifest signals availability to updaters.

Installation authorizes the service identity to manage its own Wake
release directories and restart its own services. Changes to the
service identity, host networking, PostgreSQL, or Tailscale require
separate operator action.

Qualify clean install, adoption, unattended startup, upgrade,
interrupted-upgrade recovery, and failed-start rollback on native
Windows, WSL, and generic Linux. Use disposable systems for reboot and
failure tests. Keep the first Bastion and Cooper rollout separately
approved.

Signed release metadata may withdraw a release from automatic
selection. Hold further activation of the withdrawn release, report
affected installations, and retain its immutable artifacts. Operators
can explicitly select a qualified rollback target.

Publish a small platform-native bootstrap and verification instructions
with an independently published signing key or fingerprint. Pin that key
after installation. Key rotation requires a trusted transition. Offline
installation accepts the same signed release set.

Stage updates while Codex work continues. Activate once the affected
services can quiesce without interrupting an active turn or losing
in-flight custody. If the maintenance window ends first, defer and
report the hold. Interruptions require explicit operator approval.

Check at startup and daily with jitter, with an immediate manual check
available. Download and verify outside the maintenance window when
policy permits. Apply only within the window. Keep the current release
running when GitHub is unreachable.

After automatic rollback, hold the failed release on that installation.
A newer eligible release may proceed under existing policy. Retrying
the failed release requires explicit approval tied to the original
failure receipt.
