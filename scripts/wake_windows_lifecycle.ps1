# Standalone Windows lifecycle bootstrap. Requires Windows PowerShell 5.1+.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('verify-release','install','configure','check','start','verify','remote-config')][string]$Operation,
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$')][string]$Version,
    [string]$InstallationRoot = "$env:LOCALAPPDATA\codex-wake",
    [string]$ReleaseDirectory,
    [string]$TrustedPublicKey,
    [string]$OpenSSLPath = 'C:\Program Files\Git\usr\bin\openssl.exe',
    [string]$Config,
    [string]$StableTimeConfig,
    [switch]$Fetch,
    [switch]$RequireTailscale,
    [ValidatePattern('^[A-Za-z0-9_.-]+$')][string]$TaskName = 'CodexWake-Spoke',
    [PSCredential]$ServiceCredential,
    [ValidatePattern('^[A-Za-z0-9_][A-Za-z0-9_.@-]*$')][string]$RemoteHost,
    [ValidatePattern('^/[A-Za-z0-9_./-]+$')][string]$RemoteScriptsPath,
    [ValidatePattern('^/[A-Za-z0-9_./-]+$')][string]$RemoteConfigPath,
    [ValidateRange(1,65535)][int]$RemotePort = 22,
    [string]$SSHIdentityFile,
    [string]$SSHKnownHostsFile
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Assert-Exit([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}
function Write-Receipt($Value) { $Value | ConvertTo-Json -Depth 8 -Compress }
function Write-UTF8([string]$Path, [string]$Value) {
    [IO.File]::WriteAllText($Path, $Value, (New-Object Text.UTF8Encoding($false)))
}
function Invoke-PackagedPython([string]$Source, [string[]]$Arguments) {
    $script = Join-Path $env:TEMP ('wake-lifecycle-' + [Guid]::NewGuid() + '.py')
    try {
        Write-UTF8 $script $Source
        & $python -I -B $script @Arguments
        Assert-Exit 'Packaged Python operation failed.'
    } finally { Remove-Item -LiteralPath $script -Force -ErrorAction SilentlyContinue }
}
function Get-Release {
    if (!$Version) { throw 'An exact Version is required.' }
    Join-Path $InstallationRoot "releases\$Version"
}
function Get-Python { Join-Path (Get-Release) 'python\python.exe' }
function Set-PrivateDirectory([string]$Path) {
    [void][IO.Directory]::CreateDirectory($Path)
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetOwner($identity)
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in @($identity, (New-Object Security.Principal.SecurityIdentifier('S-1-5-18')), (New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))) {
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}
function Set-PrivateFile([string]$Path) {
    $acl = Get-Acl -LiteralPath $Path
    $acl.SetOwner([Security.Principal.WindowsIdentity]::GetCurrent().User)
    Set-Acl -LiteralPath $Path -AclObject $acl
}
function Verify-Release([string]$Directory) {
    if (!(Test-Path -LiteralPath $OpenSSLPath -PathType Leaf)) { throw 'Required bootstrap prerequisite unavailable: OpenSSL with Ed25519 support. Supply OpenSSLPath.' }
    if (!$TrustedPublicKey -or !(Test-Path -LiteralPath $TrustedPublicKey -PathType Leaf)) { throw 'An independently trusted public key is required.' }
    $manifest = Join-Path $Directory 'wake-release.json'
    $signature = Join-Path $Directory 'wake-release.sig'
    if ((Get-Item -LiteralPath $manifest).Length -gt 65536 -or (Get-Item -LiteralPath $signature).Length -ne 64) { throw 'Invalid signed metadata size.' }
    & $OpenSSLPath pkeyutl -verify -rawin -pubin -inkey $TrustedPublicKey -sigfile $signature -in $manifest | Out-Null
    Assert-Exit 'Release signature verification failed.'
    $value = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
    if ($value.schema_version -ne 1 -or $value.version -cne $Version) { throw 'Release metadata does not match the requested version.' }
    $artifacts = @($value.artifacts | Where-Object { $_.target -ceq 'windows-x86_64' })
    if ($artifacts.Count -ne 2 -or @($artifacts | Where-Object component -CEQ 'wake').Count -ne 1 -or @($artifacts | Where-Object component -CEQ 'codex-modded').Count -ne 1) { throw 'Expected exactly one Windows Wake and Codex package.' }
    if ($artifacts[0].name -ieq $artifacts[1].name) { throw 'Release artifact names must differ.' }
    foreach ($artifact in $artifacts) {
        if ($artifact.name -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$' -or $artifact.sha256 -cnotmatch '^[a-f0-9]{64}$' -or $artifact.size -le 0 -or [Math]::Floor($artifact.size) -ne $artifact.size) { throw 'Invalid release artifact metadata.' }
        $path = Join-Path $Directory $artifact.name
        if ($Fetch -and !(Test-Path -LiteralPath $path)) {
            Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/CochranResearchGroup/codex-wake/releases/download/$Version/$($artifact.name)" -OutFile $path
        }
        if ((Get-Item -LiteralPath $path).Length -ne $artifact.size -or (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant() -cne $artifact.sha256) { throw "Release artifact verification failed: $($artifact.name)" }
    }
    return $artifacts
}

$InstallationRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InstallationRoot)
if ($Operation -eq 'remote-config') {
    if (!$RemoteHost -or !$RemoteScriptsPath -or !$RemoteConfigPath -or !$Config -or !$Version) { throw 'RemoteHost, RemoteScriptsPath, RemoteConfigPath, Config and Version are required.' }
    # Transfer private configuration as a file; never include its contents in
    # arguments. The target directory must already be private to the SSH user.
    $sshArguments = @('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes')
    if ($SSHIdentityFile) { $sshArguments += @('-i', (Resolve-Path -LiteralPath $SSHIdentityFile).ProviderPath) }
    if ($SSHKnownHostsFile) { $sshArguments += @('-o', ('UserKnownHostsFile=' + (Resolve-Path -LiteralPath $SSHKnownHostsFile).ProviderPath)) }
    $scpArguments = $sshArguments + @('-P', [string]$RemotePort)
    $sshArguments += @('-p', [string]$RemotePort, '-n')
    $parent = $RemoteConfigPath.Substring(0, $RemoteConfigPath.LastIndexOf('/'))
    $upload = $parent + '/.wake-upload-' + [Guid]::NewGuid()
    $preflight = 'set -e; test -d ''{0}''; test ! -e ''{1}''; test "$(stat -c %a ''{0}'')" = 700; test "$(stat -c %u ''{0}'')" = "$(id -u)"' -f $parent, $RemoteConfigPath
    & ssh.exe @sshArguments $RemoteHost $preflight
    Assert-Exit 'Remote configuration requires a new destination in a private directory owned by the SSH user.'
    try {
        & scp.exe @scpArguments (Resolve-Path -LiteralPath $Config).ProviderPath ($RemoteHost + ':' + $upload)
        Assert-Exit 'Private configuration transfer failed.'
        & ssh.exe @sshArguments $RemoteHost "set -e; umask 077; chmod 600 '$upload'; mv -n '$upload' '$RemoteConfigPath'; test ! -e '$upload'; '$RemoteScriptsPath/configure_linux_release.sh' '$Version' hub '$RemoteConfigPath'; '$RemoteScriptsPath/check_linux_release.sh' '$Version' hub"
        Assert-Exit 'Remote Linux hub configuration failed.'
    } finally {
        & ssh.exe @sshArguments $RemoteHost "rm -f -- '$upload'" | Out-Null
    }
    return
}
if ($Operation -in @('verify-release','install')) {
    if (!$Version -or !$ReleaseDirectory) { throw 'Version and ReleaseDirectory are required.' }
    if ([Environment]::Is64BitOperatingSystem -eq $false -or $env:PROCESSOR_ARCHITECTURE -notin @('AMD64','x86')) { throw 'This package requires Windows x86_64.' }
    $ReleaseDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ReleaseDirectory)
    $fetchCreated = $false
    if ($Fetch) {
        if (Test-Path -LiteralPath $ReleaseDirectory) { throw 'Fetch destination already exists.' }
        [void][IO.Directory]::CreateDirectory($ReleaseDirectory)
        $fetchCreated = $true
        try {
            foreach ($name in @('wake-release.json','wake-release.sig')) {
                Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/CochranResearchGroup/codex-wake/releases/download/$Version/$name" -OutFile (Join-Path $ReleaseDirectory $name)
            }
        } catch { Remove-Item -LiteralPath $ReleaseDirectory -Recurse -Force; throw }
    }
    try { $artifacts = Verify-Release $ReleaseDirectory }
    catch { if ($fetchCreated) { Remove-Item -LiteralPath $ReleaseDirectory -Recurse -Force }; throw }
    if ($Operation -eq 'verify-release') { Write-Receipt @{status='verified';version=$Version;target='windows-x86_64'}; return }
    $release = Get-Release
    if (Test-Path -LiteralPath $release) { throw 'Release already staged.' }
    Set-PrivateDirectory $InstallationRoot
    $pinnedKey = Join-Path $InstallationRoot 'trusted-public-key.pem'
    if (Test-Path -LiteralPath $pinnedKey) {
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $pinnedKey).Hash -ne (Get-FileHash -Algorithm SHA256 -LiteralPath $TrustedPublicKey).Hash) { throw 'Release key differs from installed trust. Use a trusted key transition.' }
    } else { Copy-Item -LiteralPath $TrustedPublicKey -Destination $pinnedKey }
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $release))
    $temporary = Join-Path (Split-Path -Parent $release) ('.stage-' + [Guid]::NewGuid())
    [void][IO.Directory]::CreateDirectory($temporary)
    try {
        foreach ($artifact in $artifacts) {
            $destination = $temporary
            if ($artifact.component -eq 'codex-modded') { $destination = Join-Path $temporary 'codex'; [void][IO.Directory]::CreateDirectory($destination) }
            & tar.exe -xzf (Join-Path $ReleaseDirectory $artifact.name) -C $destination
            Assert-Exit 'Release extraction failed.'
        }
        foreach ($required in @('python\python.exe','bin\codex-wake.cmd','codex\bin\codex.exe')) {
            if (!(Test-Path -LiteralPath (Join-Path $temporary $required) -PathType Leaf)) { throw "Package lacks $required" }
        }
        $metadata = Join-Path $temporary 'release-metadata'
        [void][IO.Directory]::CreateDirectory($metadata)
        foreach ($name in @('wake-release.json','wake-release.sig')) { Copy-Item -LiteralPath (Join-Path $ReleaseDirectory $name) -Destination $metadata }
        Copy-Item -LiteralPath $TrustedPublicKey -Destination (Join-Path $temporary 'release-metadata\trusted-public-key.pem')
        [IO.Directory]::Move($temporary, $release)
    } finally { if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Recurse -Force } }
    Write-Receipt @{status='staged';version=$Version;release=$release;target='windows-x86_64'}
    return
}
$release = Get-Release
$python = Get-Python
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Stage the complete release first.' }
$configDirectory = Join-Path $InstallationRoot 'config'
$configPath = Join-Path $configDirectory 'spoke.json'
$currentPath = Join-Path $InstallationRoot 'current.json'
if ($Operation -eq 'configure') {
    if (!$Config) { throw 'A private spoke Config file is required.' }
    $jobHelper = Join-Path $PSScriptRoot 'windows_process_job.ps1'
    if (!(Test-Path -LiteralPath $jobHelper)) { throw 'Keep windows_process_job.ps1 beside the lifecycle bootstrap.' }
    if ($ServiceCredential) {
        $account = New-Object Security.Principal.NTAccount($ServiceCredential.UserName)
        if ($account.Translate([Security.Principal.SecurityIdentifier]) -ne [Security.Principal.WindowsIdentity]::GetCurrent().User) { throw 'Run configuration as the service identity; ServiceCredential must name that same account.' }
    }
    $clockPath = $null
    if ($StableTimeConfig) { $clockPath = (Resolve-Path -LiteralPath $StableTimeConfig).ProviderPath }
    $currentExisted = Test-Path -LiteralPath $currentPath
    if ((Test-Path -LiteralPath $configPath) -or (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) { throw 'Spoke already configured; use explicit adoption or update.' }
    if (Test-Path -LiteralPath $currentPath) {
        $current = Get-Content -LiteralPath $currentPath -Raw | ConvertFrom-Json
        if ($current.version -cne $Version -or $current.release -ine $release) { throw 'Select another version through the updater.' }
    }
    $validate = @'
import json,sys
from pathlib import Path
from codex_wake.wake_network_spoke import PeerHTTPS
from codex_wake.message_owner import _private
_private(sys.argv[1])
v=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
required={'root','bindings','origin','peer_id','credential_file','owner_dsn_file','directory'}
if not isinstance(v,dict) or not required <= v.keys() <= required|{'ca_file'}: raise ValueError('Invalid spoke configuration fields')
if not isinstance(v['bindings'],dict): raise ValueError('bindings must be an object')
for key in ('root','credential_file','owner_dsn_file','directory'):
 p=Path(v[key])
 if not p.is_absolute() or not p.exists(): raise ValueError('Existing absolute file references required')
 _private(p,directory=(key=='root'))
PeerHTTPS(v['origin'],v['peer_id'],v['credential_file'],ca_file=v.get('ca_file'))
'@
    Invoke-PackagedPython $validate @($Config)
    Assert-Exit 'Spoke configuration validation failed.'
    Set-PrivateDirectory $configDirectory
    Copy-Item -LiteralPath $Config -Destination $configPath
    Set-PrivateFile $configPath
    Write-UTF8 $currentPath (@{version=$Version;release=$release} | ConvertTo-Json -Compress)
    if ($StableTimeConfig) {
        Write-UTF8 (Join-Path $configDirectory 'runtime-environment.json') (@{stable_time_config=$clockPath} | ConvertTo-Json -Compress)
    }
    Copy-Item -LiteralPath $jobHelper -Destination (Join-Path $configDirectory 'windows_process_job.ps1')
    Set-PrivateDirectory (Join-Path $InstallationRoot 'logs')
    $runner = Join-Path $configDirectory 'run-spoke.ps1'
    Write-UTF8 $runner @'
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$env:CODEX_WAKE_INSTALL_ROOT=$root
$current=Get-Content -LiteralPath (Join-Path $root 'current.json') -Raw | ConvertFrom-Json
$python=Join-Path $current.release 'python\python.exe'
$environment=Join-Path $PSScriptRoot 'runtime-environment.json'
if (Test-Path -LiteralPath $environment) {
    $settings=Get-Content -LiteralPath $environment -Raw | ConvertFrom-Json
    $env:CODEX_WAKE_STABLE_TIME_CONFIG=$settings.stable_time_config
}
. (Join-Path $PSScriptRoot 'windows_process_job.ps1')
$log=Join-Path $root 'logs\spoke.log'
$errorLog=Join-Path $root 'logs\spoke-errors.log'
$job=[WakeProcessJob]::Create()
$child=$null
try {
    $arguments='-I -B -m codex_wake.entrypoint wake-network-spoke --config "' + (Join-Path $PSScriptRoot 'spoke.json') + '" run'
    $child=Start-Process -FilePath $python -ArgumentList $arguments -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError $errorLog
    if (![WakeProcessJob]::AssignProcessToJobObject($job,$child.Handle)) {
        $failure=[Runtime.InteropServices.Marshal]::GetLastWin32Error()
        $child.Kill()
        throw "Unable to bind worker lifetime to native task: $failure"
    }
    @{kind='service_start';wrapper_pid=$PID;version=$current.version;release=$current.release} | ConvertTo-Json -Compress | Out-File -LiteralPath (Join-Path $root 'logs\invocation.json') -Encoding utf8
    $child.WaitForExit()
    $result=$child.ExitCode
} finally {
    [void][WakeProcessJob]::CloseHandle($job)
    if ($child) {$child.Dispose()}
}
exit $result
'@
    $action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$runner`""
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    try {
        if ($ServiceCredential) {
            Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -User $ServiceCredential.UserName -Password $ServiceCredential.GetNetworkCredential().Password | Out-Null
        } else {
            $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Limited
            Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
        }
    } catch {
        Remove-Item -LiteralPath $configPath,$runner -Force
        if (!$currentExisted) { Remove-Item -LiteralPath $currentPath -Force }
        if ($StableTimeConfig) { Remove-Item -LiteralPath (Join-Path $configDirectory 'runtime-environment.json') -Force -ErrorAction SilentlyContinue }
        throw
    }
    Write-Receipt @{status='configured';role='spoke';release=$release;task=$TaskName;logon= $(if ($ServiceCredential) {'password'} else {'S4U'})}
    return
}
if (!(Test-Path -LiteralPath $configPath) -or !(Test-Path -LiteralPath $currentPath)) { throw 'Configure the installation first.' }
$environmentPath = Join-Path $configDirectory 'runtime-environment.json'
if (Test-Path -LiteralPath $environmentPath) {
    $settings = Get-Content -LiteralPath $environmentPath -Raw | ConvertFrom-Json
    $env:CODEX_WAKE_STABLE_TIME_CONFIG = $settings.stable_time_config
}
$env:CODEX_WAKE_INSTALL_ROOT = $InstallationRoot
$current = Get-Content -LiteralPath $currentPath -Raw | ConvertFrom-Json
if ($current.version -cne $Version -or $current.release -ine $release) { throw 'Selected release differs from requested identity.' }
if ($Operation -eq 'check') {
    $check = @'
import json,sys
from pathlib import Path
import psycopg
v=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
with psycopg.connect(Path(v['owner_dsn_file']).read_text().strip(),connect_timeout=10) as c:
 with c.cursor() as q:
  q.execute('SELECT 1')
  if q.fetchone()!=(1,): raise RuntimeError('PostgreSQL check failed')
from codex_wake.native_clock import snapshot
clock=snapshot()
if clock.get('utc') is None: raise SystemExit('Reliable time prerequisite unavailable: '+clock['reason'])
print(json.dumps({'status':'ready','postgres':'connected','role':'spoke','clock':clock['reason']}))
'@
    Invoke-PackagedPython $check @($configPath)
    Assert-Exit 'PostgreSQL prerequisite check failed.'
    if ($RequireTailscale) {
        $state = & tailscale.exe status --json | ConvertFrom-Json
        Assert-Exit 'Tailscale prerequisite check failed.'
        if ($state.BackendState -ne 'Running') { throw 'Tailscale is not running.' }
        Write-Receipt @{status='ready';tailscale='running'}
    }
    return
}
if ($Operation -eq 'start') { Start-ScheduledTask -TaskName $TaskName; Write-Receipt @{status='start_requested';task=$TaskName}; return }
if ($Operation -eq 'verify') {
    $task = Get-ScheduledTask -TaskName $TaskName
    if ($task.State -ne 'Running') {
        $last = Get-ScheduledTaskInfo -TaskName $TaskName
        throw "Native spoke task is not running; last result $($last.LastTaskResult). Inspect $InstallationRoot\logs\spoke.log."
    }
    $processes = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.ExecutablePath -ieq $python -and $_.CommandLine -like '*codex_wake.entrypoint wake-network-spoke*' -and $_.CommandLine.Contains($configPath) })
    if ($processes.Count -ne 1) { throw 'Expected exactly one spoke process from the selected runtime/configuration.' }
    Write-Receipt @{status='running';task=$TaskName;pid=$processes[0].ProcessId;session_id=$processes[0].SessionId;release=$release;runtime_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $python).Hash.ToLowerInvariant()}
    $log = Join-Path $InstallationRoot 'logs\spoke.log'
    $invocation = Get-Content -LiteralPath (Join-Path $InstallationRoot 'logs\invocation.json') -Raw | ConvertFrom-Json
    $health = $null
    foreach ($line in Get-Content -LiteralPath $log -Encoding UTF8) {
        try { $record = $line | ConvertFrom-Json } catch { continue }
        if ($record.PSObject.Properties.Name -contains 'status') { $health = $record }
    }
    if (!$invocation -or $invocation.wrapper_pid -ne $processes[0].ParentProcessId -or $invocation.version -cne $Version -or $invocation.release -ine $release) { throw 'Role health log does not belong to the current service invocation.' }
    if (!$health) { throw 'Current service invocation has not reported role health yet.' }
    Write-Receipt $health
    if ($health.status -ne 'ready' -or @($health.failures.PSObject.Properties).Count -ne 0) { throw 'Spoke process runs but connected role health is not ready.' }
}
