# Registers a Windows scheduled task to run ai-daily every morning at 07:00 IST.
# Run this script once from an elevated PowerShell:
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\scripts\install_scheduler.ps1

$Project = "C:\Users\Mehereswar\Desktop\ai-daily"
$Python  = Join-Path $Project ".venv\Scripts\python.exe"
$Script  = Join-Path $Project "run_daily.py"
$TaskName = "AI-Daily"

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "`"$Script`"" `
    -WorkingDirectory $Project

$Trigger = New-ScheduledTaskTrigger -Daily -At 7:00am

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable

$Principal = New-ScheduledTaskPrincipal `
    -UserId $env:USERNAME `
    -LogonType S4U `
    -RunLevel Limited

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description "ai-daily: fetch + summarize today's AI/ML news"

Write-Host "Installed scheduled task '$TaskName' to run daily at 7:00am."
Write-Host "Test now: Start-ScheduledTask -TaskName $TaskName"
