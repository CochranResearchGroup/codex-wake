# #811 Windows bootstrap to updater inventory handoff

Bounded native regression qualification, 2026-12-05. Base source:
`bfd21933a88be9321c0b085bcc2d6f5cc6955583` (Plan 0271).

The Windows bootstrap added an extra trusted public key inside the immutable
release metadata directory. The shared updater stages only the signed manifest
and signature there, so registering the freshly bootstrapped release rejected
its inventory. Remove the redundant inner copy. The independent prefix trust
anchor and its mismatch rejection remain unchanged.

## Native red and green

Windows PowerShell, packaged Python 0.22.0.dev45 and native OpenSSL 3.5.5 were
used on the disposable native test roots `wake809/install4` and `install5`.
Both roots were confirmed absent before creation. No configure, start, scheduled
task, service, reboot, SSH configuration change or production installation ran.
The existing install2 and install3 roots were left untouched. The pre-existing
private StableTime client configuration was supplied only by its environment
path; no credentials were read or emitted.

Signed test set: `v0.22.0.dev45`, Wake source `bfd21933`, Wake archive SHA256
`8cba355401ecd36664c86fbfe4f3182d7ecba9a3c9c0455db188b8203256d5a0`.
Codex archive SHA256:
`bec9799946f302179df9c124eeb2a2f6ea213fb5b186f6f8c65b857b7fb6d416`.
Test public signing key only; no production signer or publication.

Install4 used the original embedded `share/lifecycle/wake_windows_lifecycle.ps1`
with `-Operation install -Version v0.22.0.dev45 -ReleaseDirectory SET
-TrustedPublicKey PUBLIC_KEY -InstallationRoot PREFIX`. Its metadata contained
`trusted-public-key.pem`, `wake-release.json`, and `wake-release.sig`.
The public `release_lifecycle.main` stage call rejected it with exit 2:
`existing stage differs from verified release`.

Install5 used an external exact-source corrected bootstrap with identical install
arguments and the same signed archives. No installed tree was patched. Its
metadata contained exactly `wake-release.json` and `wake-release.sig`.
The same stage call passed with exit 0 and receipt
`e73fc9ab39b54d4396b63df67a5ca36f`. The stage operation compared the complete
existing release inventory with newly extracted, signature-verified archives
before registering baseline inventory. Both prefix public keys matched the
supplied trust file after qualification.

The corrected script SHA256 was
`d53b31cdf5723849f14c1a2bea9c3093ad8ba2f5429fc7cecdf5237d85bbd49f` on Linux
and Windows. The actual Windows PowerShell parser returned zero errors.
`git diff --check` passed. Native public launcher confirmation and final census
are recorded below.

An initial diagnostic `python -m codex_wake` invocation used the legacy POSIX
module and failed on `fcntl`. This is separate from the supported Windows
launcher, `python -I -B -m codex_wake.entrypoint`; no frontend changes were made.

Validation tier: focused native regression. No hosted CI, broad suite, production
signer, publication, apply, activation or rollback qualification was requested.
Root integration owns re-packaging the corrected helper and the broader release
acceptance and memory closeout. This receipt proves the narrow bootstrap/stage
inventory correction only.

## Supported Windows launcher confirmation

Both final repetitions used the exact shipped Windows launcher module:

```
python.exe -I -B -m codex_wake.entrypoint lifecycle --config POLICY stage --version v0.22.0.dev45 --directory SET
```

Install4 red: exit 2, `existing stage differs from verified release`.
Install5 green: exit 0, receipt `1db70c4cb61d47bea3d99e412f7f0883`.
The persisted baseline inventory contains 5,721 files. Native local output was
retained as `wake809/issue811-red-entrypoint.txt` and
`wake809/issue811-green-entrypoint.txt`. These test artifacts are outside Git.

A fresh OS process census and Scheduled Task action census after both commands
finished found zero processes and zero tasks referring to install4 or install5.
No service or task was created by this qualification; disposable installed files
remain available for parent reconciliation. Existing service processes and
scheduled tasks were preserved.

The worker hands the source-backed outcome to the integrating owner for its
single substantive memory disposition; it does not submit a duplicate Graphiti
write from this bounded implementation lane.
