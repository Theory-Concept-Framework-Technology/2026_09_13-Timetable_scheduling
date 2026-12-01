<#
Uploads the roster package to your server over SSH and runs deploy/install.sh there (one command).

  powershell -ExecutionPolicy Bypass -File deploy\push.ps1 -Server ubuntu@203.0.113.10
  powershell -ExecutionPolicy Bypass -File deploy\push.ps1 -Server ubuntu@host -Key C:\keys\id_ed25519 -StartDate 2026-12-01

Needs the Windows OpenSSH client (ssh, scp) and tar (both ship with Windows 10/11). You will be asked for your
SSH password or key passphrase by ssh itself; nothing is stored. Re-run any time to update the plan on the server.
#>
param(
  [Parameter(Mandatory = $true)][string]$Server,
  [int]$Port = 22,
  [string]$Key = "",
  [string]$StartDate = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
foreach ($c in "ssh", "scp", "tar") { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { throw "$c not found on PATH" } }

$bundle = Join-Path $env:TEMP "diet-bundle.tgz"
Push-Location $Root
try {
  tar -czf $bundle --exclude=.env --exclude=output --exclude=.venv --exclude=__pycache__ --exclude="*.egg-info" `
      --exclude=.pytest_cache --exclude=tests roster deploy
  if ($LASTEXITCODE -ne 0) { throw "tar failed" }
} finally { Pop-Location }

$sshOpts = @("-p", $Port)
$scpOpts = @("-P", $Port)
if ($Key) { $sshOpts += @("-i", $Key); $scpOpts += @("-i", $Key) }

Write-Host "Uploading to $Server ..."
scp @scpOpts $bundle "${Server}:/tmp/diet-bundle.tgz"
if ($LASTEXITCODE -ne 0) { throw "scp failed" }

$args = if ($StartDate) { "--start-date $StartDate" } else { "" }
$remote = "rm -rf /tmp/diet-bundle && mkdir -p /tmp/diet-bundle && tar -xzf /tmp/diet-bundle.tgz -C /tmp/diet-bundle && bash /tmp/diet-bundle/deploy/install.sh $args"
Write-Host "Installing on the server (you will be asked to press Enter after subscribing in the ntfy app) ..."
ssh @sshOpts -t $Server $remote
if ($LASTEXITCODE -ne 0) { throw "remote install failed (exit $LASTEXITCODE)" }
Remove-Item $bundle -ErrorAction SilentlyContinue
