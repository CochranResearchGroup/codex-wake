# Run as the Windows owner of the selected WSL distribution.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Configuration)
$ErrorActionPreference = 'Stop'
$statusFile = Join-Path (Split-Path -Parent $Configuration) 'startup-status.json'
function Write-StartupStatus([string]$State, [object]$ChildPid=$null, [object]$ExitCode=$null) {
    @{state=$State; runner_pid=$PID; child_pid=$ChildPid; exit_code=$ExitCode} |
        ConvertTo-Json -Compress | Set-Content -LiteralPath $statusFile -Encoding UTF8
}
Write-StartupStatus 'loading'
$lxss = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
@{windows_sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value;
  windows_owner=[Security.Principal.WindowsIdentity]::GetCurrent().Name;
  user_profile=$env:USERPROFILE; lxss_present=(Test-Path $lxss);
  distributions=@(Get-ChildItem -LiteralPath $lxss -ErrorAction SilentlyContinue |
    ForEach-Object {(Get-ItemProperty -LiteralPath $_.PSPath).DistributionName})} |
    ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'startup-context.json') -Encoding UTF8
$config = Get-Content -LiteralPath $Configuration -Raw | ConvertFrom-Json
if ($config.schema_version -ne 1 -or $config.platform -ne 'wsl') { throw 'Unsupported WSL startup configuration' }
if ($config.distribution -notmatch '^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$' -or
    $config.linux_user -notmatch '^[a-z_][a-z0-9_-]{0,31}$' -or
    $config.linux_entrypoint -notmatch '^/[A-Za-z0-9_./-]+$') {
    throw 'WSL startup requires a named distribution/user and an absolute entrypoint without spaces or shell metacharacters.'
}
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
. (Join-Path $PSScriptRoot 'windows_process_job.ps1')
# Retain Windows-side custody across distribution loss. Task Scheduler retry
# alone did not restart a manually invoked task after WSL termination.
while ($true) {
    Write-StartupStatus 'starting'
    $job = [WakeProcessJob]::Create()
    try {
        # WSL's native option parser preserved quotes around --distribution in
        # the qualified Start-Process path. All tokens are validated above.
        $arguments = '--distribution {0} --user {1} --exec {2} run' -f $config.distribution,$config.linux_user,$config.linux_entrypoint
        $child = Start-Process -FilePath $wsl -ArgumentList $arguments -NoNewWindow -PassThru `
            -RedirectStandardOutput (Join-Path $PSScriptRoot 'startup.stdout.log') `
            -RedirectStandardError (Join-Path $PSScriptRoot 'startup.stderr.log')
        if (-not [WakeProcessJob]::AssignProcessToJobObject($job,$child.Handle)) {
            Stop-Process -Id $child.Id -Force -ErrorAction SilentlyContinue
            throw 'Could not establish ownership of the WSL lifetime process.'
        }
        Write-StartupStatus 'running' $child.Id
        $child.WaitForExit()
        Write-StartupStatus 'retrying' $child.Id $child.ExitCode
        Write-Warning "WSL Wake lifetime ended with status $($child.ExitCode); retrying the configured distribution."
    } finally {
        [WakeProcessJob]::CloseHandle($job) | Out-Null
    }
    Start-Sleep -Seconds 10
}
