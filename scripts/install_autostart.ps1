# Registers a scheduled task that keeps the AI Daily server + tunnel running,
# auto-starting at login and restarting if it stops. One-time, current user
# (no admin needed). Pair with the existing "AI-Daily" 7am refresh task.
#
#   .\scripts\install_autostart.ps1

$proj   = "C:\Users\Mehereswar\Desktop\ai-daily"
$script = Join-Path $proj "scripts\serve_permanent.ps1"
$name   = "AI-Daily-Server"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
  -WorkingDirectory $proj

$trigger = New-ScheduledTaskTrigger -AtLogOn

$settings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger `
  -Settings $settings -Force `
  -Description "Keeps the AI Daily app server + public tunnel running" | Out-Null

Write-Host "Installed '$name' — server + tunnel will auto-start at login."
Write-Host "Start it now without logging out:  Start-ScheduledTask -TaskName $name"
