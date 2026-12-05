# Windows #809 bounded handoff

Implementation commits: 351afe88, 73e9e951, d77dbd0d on
`feat/issue809-windows-updater`, based on ad483859.
Only shared-core edit is the approved three-line WindowsServices routing branch.

Native S4U/Limited evidence:

- Signed A/B pairs staged by the actual lifecycle CLI: receipts
  447f716c3ad64bd6adf5ec841788db40 and 5a0c129f906a4636a160fa9a90c8d409.
- Default configuration returned checks_enabled=true, automatic_apply=false.
  Startup trigger and periodic15min task registered with S4U(2)/Limited(0).
- Limited native CLI verify passed: receipt9ee1c7e90c054f32b3e488562e439a1a.
  Role PID78640, wrapper80076, session0, ready with no failures.
- Periodic check ran and rejected public dev44 against the disposable signing
  key, receipt4f654d73440b4606a231be5b4967c9de. No activation occurred.
- Actual limited apply B held safely before effects, receipt
  0471cb559881424aa2e7cc69e651c377, session_or_custody_busy; attempt=null/A retained.
- Diagnostic isolated persistent system conhost.exe PID86164, parent80076.
  Corrected quiescence accepts at most one exact SystemRoot/System32/conhost.exe
  child of the verified launcher; unknown descendants still hold. Focused
  test_windows_release_services.py passes its genuine/foreign/owned-work cases.
- A installed spoke hash8c054d311a4f5053262d6023e539d25f76635d35e3c12bdc3c5f73a80a6b76ce
  and admission hash356c63fddd84d291f0a061ad3ca2c920df712ef47bc2856b3c4e61c1c4496368
  match ad483859. Role/updater launchers both set CODEX_WAKE_INSTALL_ROOT.
  The installation's actual admission.lock accumulated63 bytes.
- One read-only stack sample caught baseline inventory inside Path.stat/lstat;
  it later completed. No inventory defect/path was established or code changed.

Corrected C staged, receiptf13d9fa2e4d640c29dc8a126f769827d.
D metadata initially failed because WSL's mounted-file hash read returned ENOMEM.
This was a bridge/helper read failure, not an archive/native-service failure.
D hash/metadata were recovered using native Windows and its signature verified.
No C/D activation run was started inside this worker packet.

## Artifacts and source identity

Windows base: C:\Users\ecoch\AppData\Local\Temp\wake809

- assets\c\ and assets\d\ contain complete signed sets with hardlinked Codex.
- C Wake43896223 bytes, SHA2568f4704df0857d9ba24f80dcd728bbb5af93fb5026ab6e218c0fabd5d19b782da.
- D Wake43896225 bytes, SHA2560116f73478f46d9f3a934411a62fdddc5f65eba8a0569e9026887edc284bd657.
- Codex212314785 bytes, SHA256bec9799946f302179df9c124eeb2a2f6ea213fb5b186f6f8c65b857b7fb6d416,
  source ca0782cfc0d8a0f2008b2f6d8eb727557e5ed664, version0.171.0.
- Corrected adapter SHA256ec5279e3e84f4c1652bc965223e1114b86d81f1c321d20ce9e6b28b5de37d4bd.
- Final external stable runner SHA256d1b2f7b60f17f4d6a1a6d6f4812c60b8a4b67bbc4ef36adaac9d1115ca9318b5.
- Configure script SHA2566e7649ad04533df04250912a183f2a53bed8879718fb4337b4229626eb66c5e5.
- Public test key: Windows base\key.pub.pem. Private disposable test key:
  /tmp/wake809/key.pem. These are test trust, never production release keys.
- Candidate runtime is a development composite of ad483859 source plus the
  recorded Windows module/routing. Manifest revision retains that base identity.
  Final external bootstrap postdates embedded candidate scripts. New coherent
  source-built publication remains #811; no publication is authorized here.

## Resume exactly one native acceptance attempt

Use SSH cooper-winadmin to run a native PowerShell script. No host reboot.
Do not rerun prepare2.ps1: its hardlinks already exist.

```powershell
$r="$env:TEMP\wake809"
$p="$r\install2"
& "$r\bundle\python\python.exe" -I -B -m codex_wake.entrypoint lifecycle `
  --config "$p\bootstrap-policy.json" stage --version v0.22.0.dev44-w809d `
  --directory "$r\assets\d"
if ($LASTEXITCODE) {throw 'D staging failed'}
[IO.File]::WriteAllText("$p\current.json",(@{version='v0.22.0.dev44-w809c';release="$p\releases\v0.22.0.dev44-w809c"}|ConvertTo-Json -Compress),(New-Object Text.UTF8Encoding($false)))
& "$env:TEMP\wake809-configure2.ps1"
& "$env:TEMP\wake809-register-test2.ps1"
```

The latter starts limited-context verify. Once Wake809-LimitedProof2 is ready
and verification passed, run these separately, waiting for each task to finish:

```powershell
& "$env:TEMP\wake809-trigger2.ps1" -Operation apply
& "$env:TEMP\wake809-inspect2.ps1"
& "$env:TEMP\wake809-trigger2.ps1" -Operation rollback
& "$env:TEMP\wake809-inspect2.ps1"
```

They invoke the real stable runner: applyD/manual and rollbackC. Policies,
state/receipts and logs live under install2. No injected lifecycle loader.
Synthetic peer windows8092 is enrolled; its owner DB uses the existing disposable
PostgreSQL. Configuration references existing Windows StableTime privately.
Full failed-start, interrupted-recovery and reboot Windows qualification remains
unrun; do not infer it from Linux or these candidate checks.

## End state

All five superseded Wake809 tasks unregistered; final native census reports
zero Wake809 tasks and zero executables under the entire Windows base.
Install2 has stagedC and its bootstrap policy, with no current selection or
registered service. D signed metadata is ready; D remains unstaged.
No old updater or role PID is retained. Shared hub/PostgreSQL and WSL808 canary
were untouched. Keep artifacts/cache and test key for the coordinator's next
attempt; remove the temporary test key after qualification no longer needs it.
