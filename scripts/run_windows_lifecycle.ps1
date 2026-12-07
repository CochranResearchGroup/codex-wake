# Stable updater launcher, retained outside current.json selection.
[CmdletBinding()]
param(
    [string]$InstallationRoot = "$env:LOCALAPPDATA\codex-wake",
    [string]$Policy,
    [ValidateSet('check','stage','apply','rollback','tick','status','verify','reconcile')][string]$Operation='tick',
    [string]$Version,
    [string]$Directory,
    [switch]$Manual,
    [switch]$Startup,
    [string]$RetryReceipt
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$env:CODEX_WAKE_INSTALL_ROOT=$InstallationRoot
if (!$Policy) {$Policy=Join-Path $InstallationRoot 'config\lifecycle.json'}
$environment=Join-Path $InstallationRoot 'config\runtime-environment.json'
if (Test-Path -LiteralPath $environment) {
    $settings=Get-Content -LiteralPath $environment -Raw|ConvertFrom-Json
    $env:CODEX_WAKE_STABLE_TIME_CONFIG=$settings.stable_time_config
}
if (-not ('WakeProcessJob' -as [type])) { . (Join-Path $PSScriptRoot 'windows_process_job.ps1') }
function Invoke-Lifecycle([string]$Selected,[string[]]$Arguments) {
    if ($Selected -cnotmatch '^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$') {throw 'Invalid retained release selection'}
    $python=Join-Path $InstallationRoot "releases\$Selected\python\python.exe"
    if (!(Test-Path -LiteralPath $python)) {throw 'Retained lifecycle runtime unavailable'}
    $values=@('-I','-B','-m','codex_wake.entrypoint','lifecycle','--config',$Policy)+$Arguments
    $quoted=foreach ($value in $values) {'"'+([regex]::Replace([regex]::Replace($value,'(\\*)"','$1$1\"'),'(\\+)$','$1$1'))+'"'}
    $logs=Join-Path $InstallationRoot 'logs'
    [void][IO.Directory]::CreateDirectory($logs)
    $identifier=[Guid]::NewGuid().ToString('N')
    $output=Join-Path $logs ('lifecycle-'+$identifier+'.jsonl')
    $errors=Join-Path $logs ('lifecycle-'+$identifier+'.errors')
    $job=[WakeProcessJob]::Create()
    $child=$null
    try {
        $child=Start-Process -FilePath $python -ArgumentList ($quoted -join ' ') -PassThru -NoNewWindow -RedirectStandardOutput $output -RedirectStandardError $errors
        if (![WakeProcessJob]::AssignProcessToJobObject($job,$child.Handle)) {
            $child.Kill();throw 'Unable to bind updater process lifetime to its native task'
        }
        $child.WaitForExit()
        if (Test-Path -LiteralPath $output) {[Console]::Out.Write((Get-Content -LiteralPath $output -Raw))}
        if ((Test-Path -LiteralPath $errors) -and (Get-Item -LiteralPath $errors).Length) {[Console]::Error.Write((Get-Content -LiteralPath $errors -Raw))}
        return $child.ExitCode
    } finally {
        [void][WakeProcessJob]::CloseHandle($job)
        if ($child) {$child.Dispose()}
    }
}
$arguments=@($Operation)
if ($Version) {$arguments+=@('--version',$Version)}
if ($Directory) {$arguments+=@('--directory',$Directory)}
if ($Manual) {$arguments+='--manual'}
if ($Startup) {$arguments+='--startup'}
if ($RetryReceipt) {$arguments+=@('--retry-receipt',$RetryReceipt)}
$statePath=Join-Path $InstallationRoot 'lifecycle\state.json'
if (Test-Path -LiteralPath $statePath) {
    $state=Get-Content -LiteralPath $statePath -Raw|ConvertFrom-Json
    if ($state.attempt) {
        if ($Operation -eq 'reconcile') {exit (Invoke-Lifecycle $state.attempt.previous $arguments)}
        $code=Invoke-Lifecycle $state.attempt.previous @('reconcile')
        if ($code -ne 0) {exit $code}
        $state=Get-Content -LiteralPath $statePath -Raw|ConvertFrom-Json
    }
    if ($state.PSObject.Properties.Name -contains 'active' -and $state.active) {
        $code=Invoke-Lifecycle $state.active.previous @('verify')
        if ($code -ne 0 -or $Operation -eq 'verify') {exit $code}
    }
}
$current=Get-Content -LiteralPath (Join-Path $InstallationRoot 'current.json') -Raw|ConvertFrom-Json
$expected=Join-Path $InstallationRoot "releases\$($current.version)"
if ($current.release -ine $expected) {throw 'Current release pointer differs from installation root'}
exit (Invoke-Lifecycle $current.version $arguments)
