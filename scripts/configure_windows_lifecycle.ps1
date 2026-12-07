# Enable native startup and daily checks. Applying an update is opt-in.
[CmdletBinding()]
param(
    [string]$InstallationRoot="$env:LOCALAPPDATA\codex-wake",
    [ValidateSet('stable','prerelease')][string]$Channel='stable',
    [ValidatePattern('^[A-Za-z0-9_.-]+$')][string]$SpokeTask='CodexWake-Spoke',
    [ValidatePattern('^[A-Za-z0-9_.-]+$')][string]$UpdaterTask='CodexWake-Update',
    [switch]$EnableAutomaticApply,
    [ValidateRange(0,24)][double]$MaintenanceStartUtc,
    [ValidateRange(0,24)][double]$MaintenanceEndUtc
)
$ErrorActionPreference='Stop'
if ($EnableAutomaticApply -and (!($PSBoundParameters.ContainsKey('MaintenanceStartUtc')) -or !($PSBoundParameters.ContainsKey('MaintenanceEndUtc')) -or $MaintenanceStartUtc -ge $MaintenanceEndUtc)) {throw 'Automatic application requires an explicit increasing UTC maintenance window'}
$configuration=Join-Path $InstallationRoot 'config'
$policy=Join-Path $configuration 'lifecycle.json'
if (Test-Path -LiteralPath $policy) {throw 'Lifecycle policy already exists; preserve and edit it explicitly'}
$current=Get-Content -LiteralPath (Join-Path $InstallationRoot 'current.json') -Raw|ConvertFrom-Json
$key=Join-Path $InstallationRoot 'trusted-public-key.pem'
if (!(Test-Path -LiteralPath $key)) {throw 'Installed release trust pin unavailable'}
foreach ($name in @($UpdaterTask,($UpdaterTask+'-Startup'))) {if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {throw 'Native updater task already exists'}}
$bin=Join-Path $InstallationRoot 'bin'
[void][IO.Directory]::CreateDirectory($bin)
foreach ($script in @('run_windows_lifecycle.ps1','windows_process_job.ps1')) {Copy-Item -LiteralPath (Join-Path $PSScriptRoot $script) -Destination $bin}
$value=@{prefix=$InstallationRoot;target='windows-x86_64';trusted_key=$key;channel=$Channel;checks_enabled=$true;automatic_apply=[bool]$EnableAutomaticApply;service_manager='windows-task';roles=@('spoke');spoke_task=$SpokeTask;configuration_directory=$configuration}
if ($EnableAutomaticApply) {$value.maintenance_utc=@($MaintenanceStartUtc,$MaintenanceEndUtc)}
[IO.File]::WriteAllText($policy,($value|ConvertTo-Json -Depth 5 -Compress),(New-Object Text.UTF8Encoding($false)))
$acl=Get-Acl -LiteralPath $policy;$acl.SetOwner([Security.Principal.WindowsIdentity]::GetCurrent().User);Set-Acl -LiteralPath $policy -AclObject $acl
$runner=Join-Path $bin 'run_windows_lifecycle.ps1'
$arguments="-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$runner`" -InstallationRoot `"$InstallationRoot`" -Operation tick"
$action=New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument $arguments
$startupAction=New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument ($arguments+' -Startup')
# Fifteen-minute native maintenance ticks honor the engine's daily+jitter check
# clock and allow application inside a narrower opted-in maintenance window.
$periodic=New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes 15)
$startup=New-ScheduledTaskTrigger -AtStartup
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Limited
try {
    Register-ScheduledTask -TaskName $UpdaterTask -Action $action -Trigger $periodic -Settings $settings -Principal $principal|Out-Null
    Register-ScheduledTask -TaskName ($UpdaterTask+'-Startup') -Action $startupAction -Trigger $startup -Settings $settings -Principal $principal|Out-Null
} catch {
    Unregister-ScheduledTask -TaskName $UpdaterTask -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $policy -Force
    throw
}
@{status='configured';configuration=$policy;checks_enabled=$true;automatic_apply=[bool]$EnableAutomaticApply;tasks=@($UpdaterTask,($UpdaterTask+'-Startup'))}|ConvertTo-Json -Compress
