<#
Opens the server's status page on THIS PC through an SSH tunnel. Nothing stays running on the server:
the tiny viewer starts when you run this and stops when you press Ctrl+C. Zero memory used while you are not looking,
and the page is never exposed to the internet.

  powershell -ExecutionPolicy Bypass -File deploy\view.ps1 -Server youruser@YOUR_SERVER_IP [-Key C:\keys\id_ed25519] [-Port 8088]

Then browse http://localhost:8088 (opened for you). Stop with Ctrl+C.
#>
param(
  [Parameter(Mandatory = $true)][string]$Server,
  [int]$Port = 8088,
  [int]$SshPort = 22,
  [string]$Key = "",
  [string]$AppDir = "~/diet-roster"
)
$ErrorActionPreference = "Stop"
if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) { throw "ssh not found on PATH (enable the Windows OpenSSH client)" }

$sshArgs = @("-p", $SshPort, "-L", "${Port}:127.0.0.1:${Port}")
if ($Key) { $sshArgs += @("-i", $Key) }
# python3's built-in server, bound to the server's own loopback only (reachable solely through this tunnel)
$remote = "cd $AppDir/site && python3 -m http.server $Port --bind 127.0.0.1"

Write-Host "Opening http://localhost:$Port through the tunnel. Press Ctrl+C to stop."
Start-Job -ScriptBlock { param($p) Start-Sleep 3; Start-Process "http://localhost:$p" } -ArgumentList $Port | Out-Null
ssh @sshArgs $Server $remote
