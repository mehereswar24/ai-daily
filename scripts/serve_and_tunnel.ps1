# Starts the AI Daily server and a public HTTPS tunnel so your phone (and the
# APK) can reach it from anywhere.
#
# NOTE: this EXPOSES your local server to the public internet via a random
# https URL (catalog browse, /chat, /search). Only run it when you want the
# app reachable off your network. Stop it with Ctrl+C.
#
#   .\scripts\serve_and_tunnel.ps1

$proj = "C:\Users\Mehereswar\Desktop\ai-daily"
$py   = Join-Path $proj ".venv\Scripts\python.exe"
$cf   = Join-Path $env:USERPROFILE "cloudflared.exe"

# 1. start the app server (background)
Start-Process -FilePath $py -ArgumentList "-m","chat","8765" -WorkingDirectory $proj -WindowStyle Hidden
Start-Sleep -Seconds 2
Write-Host "Server running on http://localhost:8765"

# 2. open a public HTTPS tunnel — copy the https://*.trycloudflare.com URL it prints
Write-Host "Opening public tunnel (copy the https URL below for your phone / PWABuilder)..."
& $cf tunnel --url http://localhost:8765
