# Starts the AI Daily server + a PERMANENT tunnel, kept running for the app.
# Configure the stable URL in .env (one of):
#   NGROK_DOMAIN=yourname.ngrok-free.app        # recommended (free static domain)
#   CF_TUNNEL_NAME=ai-daily                      # if you made a named Cloudflare tunnel
# If neither is set, falls back to a temporary cloudflared quick tunnel.
#
# This is launched automatically at login by install_autostart.ps1.

$proj = "C:\Users\Mehereswar\Desktop\ai-daily"
$py   = Join-Path $proj ".venv\Scripts\python.exe"
$envf = Join-Path $proj ".env"

$tunnel = "tailscale"; $ngrokDomain = $null; $cfName = $null
if (Test-Path $envf) {
  foreach ($line in Get-Content $envf) {
    if ($line -match '^\s*TUNNEL\s*=\s*(.+?)\s*$')        { $tunnel     = $Matches[1].Trim() }
    if ($line -match '^\s*NGROK_DOMAIN\s*=\s*(.+?)\s*$')  { $ngrokDomain = $Matches[1].Trim() }
    if ($line -match '^\s*CF_TUNNEL_NAME\s*=\s*(.+?)\s*$') { $cfName     = $Matches[1].Trim() }
  }
}

if ($tunnel -eq "tailscale") {
  # Tailscale's own service keeps the public Funnel up across reboots
  # (set once with:  tailscale funnel --bg 8765). We only run the app server,
  # foreground, so this scheduled task stays alive with it.
  Start-Process -FilePath $py -ArgumentList "-m","chat","8765" -WindowStyle Hidden -Wait
}
else {
  # Other tunnels run alongside the server.
  Start-Process -FilePath $py -ArgumentList "-m","chat","8765" -WorkingDirectory $proj -WindowStyle Hidden
  Start-Sleep -Seconds 2
  if ($ngrokDomain) {
    $ngrok = (Get-Command ngrok -ErrorAction SilentlyContinue).Source
    if (-not $ngrok) { $ngrok = Join-Path $env:USERPROFILE "ngrok.exe" }
    Start-Process -FilePath $ngrok -ArgumentList "http","--domain=$ngrokDomain","8765" -WindowStyle Hidden -Wait
  }
  elseif ($cfName) {
    $cf = Join-Path $env:USERPROFILE "cloudflared.exe"
    Start-Process -FilePath $cf -ArgumentList "tunnel","run",$cfName -WindowStyle Hidden -Wait
  }
  else {
    $cf = Join-Path $env:USERPROFILE "cloudflared.exe"
    Start-Process -FilePath $cf -ArgumentList "tunnel","--url","http://localhost:8765" -WindowStyle Hidden -Wait
  }
}
