<#
Windows PC alternative to the server: one Task Scheduler task that runs `python -m roster tick` every 5 minutes.
`tick` sends whatever is due (IST times from targets.yaml) and not yet sent, retries failures, and catches up
after the PC was off (but skips alerts more than 45 minutes late). The PC must be on for alerts to arrive.

  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1          # install
  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1 -Remove  # remove

Settings are read from roster\.env (copy roster\.env.example first and set NTFY_TOPIC).
Run only ONE scheduler (server OR this PC), otherwise every alert arrives twice.
NOTE: not exercised in the build session (it would register a real task); check with: schtasks /query /tn DietRosterTick
#>
param([switch]$Remove)

$Root   = Split-Path -Parent $PSScriptRoot
$Work   = Join-Path $Root "roster"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Name   = "DietRosterTick"

if ($Remove) {
  Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
  "removed $Name"
  exit 0
}
if (-not (Test-Path $Python)) { throw "Run run.bat once first (it creates .venv). Missing: $Python" }
if (-not (Test-Path (Join-Path $Work ".env"))) { Write-Warning "roster\.env not found: copy roster\.env.example and set NTFY_TOPIC, or nothing will be sent." }

$action   = New-ScheduledTaskAction -Execute $Python -Argument "-m roster tick" -WorkingDirectory $Work
$trigger  = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4)
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
"registered $Name (every 5 minutes). Check: schtasks /query /tn $Name /v"
