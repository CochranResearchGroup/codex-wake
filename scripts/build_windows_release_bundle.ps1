# Assemble a Wake package with an offline Windows Python runtime and wheels.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PythonArchive,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$PythonSha256,
    [Parameter(Mandatory)][string]$Wheelhouse,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$')][string]$WakeVersion,
    [Parameter(Mandatory)][string]$Output
)

$ErrorActionPreference = 'Stop'
$runtime = (Resolve-Path -LiteralPath $PythonArchive).ProviderPath
$wheels = (Resolve-Path -LiteralPath $Wheelhouse).ProviderPath
$outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
if (Test-Path -LiteralPath $outputPath) {
    throw "Output already exists: $outputPath"
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $runtime).Hash -ne $PythonSha256) {
    throw 'Python runtime digest did not match.'
}

$staging = Join-Path (Split-Path -Parent $outputPath) ('.wake-bundle-' + [Guid]::NewGuid())
$bundle = Join-Path $staging 'bundle'
[void][IO.Directory]::CreateDirectory($bundle)
try {
    & tar.exe -xzf $runtime -C $bundle
    if ($LASTEXITCODE -ne 0) { throw 'Python runtime extraction failed.' }
    $python = Join-Path $bundle 'python\python.exe'
    & $python -I -m pip --isolated install --disable-pip-version-check --no-index --only-binary=:all: --find-links $wheels "codex-wake[mcp,postgres,release]==$WakeVersion"
    if ($LASTEXITCODE -ne 0) { throw 'Offline Wake installation failed.' }
    & $python -I -m pip --isolated check
    if ($LASTEXITCODE -ne 0) { throw 'Wake dependency verification failed.' }

    $bin = Join-Path $bundle 'bin'
    [void][IO.Directory]::CreateDirectory($bin)
    $entrypoints = @{ 'codex-wake' = 'entrypoint'; 'codex-wake-mcp' = 'mcp_server' }
    foreach ($entry in $entrypoints.GetEnumerator()) {
        $launcher = '@"%~dp0..\python\python.exe" -I -B -m codex_wake.{0} %*' -f $entry.Value
        Set-Content -LiteralPath (Join-Path $bin ($entry.Key + '.cmd')) -Encoding ASCII -Value $launcher
    }
    & $python -I -B -m codex_wake.entrypoint release-set --help | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Wake entrypoint failed.' }

    $share = Join-Path $bundle 'share'
    $lifecycle = Join-Path $share 'lifecycle'
    [void][IO.Directory]::CreateDirectory($lifecycle)
    foreach ($script in @('wake_windows_lifecycle.ps1', 'windows_process_job.ps1', 'register_wsl_release_startup.ps1', 'run_wsl_release.ps1', 'configure_windows_lifecycle.ps1', 'run_windows_lifecycle.ps1')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $script) -Destination $lifecycle
    }
    $compatibility = @{ state_schema = 1; peer_protocol = 1; rollback_readable = @(1) } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText((Join-Path $share 'wake-lifecycle.json'), $compatibility, (New-Object Text.UTF8Encoding($false)))

    $archive = Join-Path $staging 'result.tar.gz'
    & tar.exe -czf $archive -C $bundle .
    if ($LASTEXITCODE -ne 0) { throw 'Wake archive creation failed.' }
    [IO.File]::Move($archive, $outputPath)
    Get-FileHash -Algorithm SHA256 -LiteralPath $outputPath
} finally {
    Remove-Item -LiteralPath $staging -Recurse -Force
}
