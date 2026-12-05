# Run as the Windows owner of the selected WSL distribution.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Configuration)
$ErrorActionPreference = 'Stop'
$config = Get-Content -LiteralPath $Configuration -Raw | ConvertFrom-Json
if ($config.schema_version -ne 1 -or $config.platform -ne 'wsl') { throw 'Unsupported WSL startup configuration' }
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
& $wsl --distribution $config.distribution --user $config.linux_user --exec $config.linux_entrypoint run
if ($LASTEXITCODE -ne 0) { throw "WSL Wake startup exited with status $LASTEXITCODE" }
