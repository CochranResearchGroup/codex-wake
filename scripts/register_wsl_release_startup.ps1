# Register boot startup for one independently installed WSL Wake spoke.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$')][string]$Distribution,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z_][a-z0-9_-]{0,31}$')][string]$LinuxUser,
    [Parameter(Mandatory=$true)][ValidatePattern('^/[A-Za-z0-9_./-]+$')][string]$LinuxEntrypoint,
    [string]$StateRoot = (Join-Path $env:LOCALAPPDATA 'CodexWake\wsl'),
    [System.Management.Automation.PSCredential]$Credential,
    [switch]$Unregister
)
$ErrorActionPreference = 'Stop'
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$identity = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run elevated as the Windows account that owns this WSL distribution to register boot startup.'
}
$taskName = "CodexWake-WSL-$Distribution-$LinuxUser"
if ($Unregister) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction Stop
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
    @{status='unregistered';task=$taskName} | ConvertTo-Json -Compress
    return
}
if ($Credential) {
    $credentialSid = ([Security.Principal.NTAccount]::new($Credential.UserName)).Translate([Security.Principal.SecurityIdentifier]).Value
    if ($credentialSid -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value) {
        throw 'Startup credential must belong to the current Windows distribution owner.'
    }
}
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { throw "Startup task already exists: $taskName" }
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
$probeText = & $wsl --distribution $Distribution --user $LinuxUser --exec $LinuxEntrypoint probe
if ($LASTEXITCODE -ne 0) { throw 'WSL installation probe failed; no startup task registered.' }
$probe = ($probeText -join "`n") | ConvertFrom-Json
if ($probe.status -ne 'configured' -or $probe.distribution -cne $Distribution -or $probe.user -cne $LinuxUser) {
    throw 'WSL installation identity differs from requested distribution/user.'
}
$directory = Join-Path $StateRoot "$Distribution-$LinuxUser"
if (Test-Path -LiteralPath $directory) { throw "Startup configuration already exists: $directory" }
New-Item -ItemType Directory -Path $directory | Out-Null
$runner = Join-Path $directory 'run_wsl_release.ps1'
$config = Join-Path $directory 'startup.json'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'run_wsl_release.ps1') -Destination $runner
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'windows_process_job.ps1') -Destination $directory
@{schema_version=1; platform='wsl'; distribution=$Distribution; linux_user=$LinuxUser;
  linux_entrypoint=$LinuxEntrypoint; windows_owner=$owner; installation=$probe} |
    ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $config -Encoding UTF8
$action = New-ScheduledTaskAction -Execute (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') `
    -Argument ('-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -Configuration "{1}"' -f $runner,$config)
$trigger = New-ScheduledTaskTrigger -AtStartup
$logonType = if ($Credential) { 'Password' } else { 'S4U' }
$principal = New-ScheduledTaskPrincipal -UserId $owner -LogonType $logonType -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$definition = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings
if ($Credential) {
    Register-ScheduledTask -TaskName $taskName -InputObject $definition -User $owner -Password $Credential.GetNetworkCredential().Password | Out-Null
} else {
    Register-ScheduledTask -TaskName $taskName -InputObject $definition | Out-Null
}
@{status='registered'; task=$taskName; distribution=$Distribution; linux_user=$LinuxUser;
  windows_owner=$owner; startup='boot'; logon_type=$logonType; startup_verified=$false; configuration=$config; installation=$probe} |
    ConvertTo-Json -Depth 6 -Compress
