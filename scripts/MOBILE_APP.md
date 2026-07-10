# AI Daily — mobile app (APK) + morning push notifications

The digest is now an installable **PWA** with **Web Push**. You get a real
Android **APK** by wrapping that PWA. The app opens your full digest and
receives a push every morning after the 7am job runs.

Everything below needs one thing the build can't do for you: a **public HTTPS
URL** for your PC's server (the data lives locally). We use your existing
`cloudflared.exe` for that.

## 1. Put the app online (one terminal, keep it running)

```powershell
cd C:\Users\Mehereswar\Desktop\ai-daily
.\scripts\serve_and_tunnel.ps1
```

It starts the server and prints a public URL like
`https://something-random.trycloudflare.com`. Copy it. (This exposes the
server publicly while it runs — stop with Ctrl+C when you don't need it.)

> The quick-tunnel URL changes each run. For a permanent app, create a free
> **named** Cloudflare tunnel (stable URL) — see step 4.

## 2. Try it on your phone right now (no APK needed)

Open that `https://…trycloudflare.com` URL in **Chrome on Android** →
menu → **Add to Home screen**. That installs the app. Open it, tap **🔔 Alerts**,
allow notifications. You'll get a test push immediately, and the morning
briefing every day after the 7am run.

## 3. Build the APK

**Easiest — PWABuilder (no local Android SDK):**
1. Go to <https://www.pwabuilder.com>
2. Paste your `https://…trycloudflare.com` URL → **Start**.
3. **Package For Stores → Android → Download** → you get a signed `.apk`
   (and `.aab`). Sideload the `.apk` on your phone.

**Or local build — Bubblewrap (Node + Java already installed):**
```powershell
npm install -g @bubblewrap/cli
bubblewrap init --manifest https://<your-url>/manifest.webmanifest
bubblewrap build      # first run downloads the Android SDK; then signs the APK
# -> app-release-signed.apk
```

The APK uses the same Web Push subscription, so morning notifications work in
the installed app.

## 4. PERMANENT setup (stable URL + auto-start)

A `trycloudflare` URL is temporary and changes on restart, which breaks the
installed app/APK. Make it permanent in 3 steps:

### a) Get a free stable URL — ngrok (recommended, no domain needed)
1. Sign up free at <https://dashboard.ngrok.com> and install ngrok
   (`winget install ngrok`  or download ngrok.exe to your home folder).
2. One-time auth:  `ngrok config add-authtoken <YOUR_TOKEN>`
3. In the ngrok dashboard → **Domains** → claim your free static domain
   (e.g. `yourname.ngrok-free.app`).
4. Add it to `.env`:
   ```
   NGROK_DOMAIN=yourname.ngrok-free.app
   ```

*(Alternative if you own a domain: a Cloudflare named tunnel — `cloudflared login`,
`cloudflared tunnel create ai-daily`, route DNS to it, then set
`CF_TUNNEL_NAME=ai-daily` in `.env`.)*

### b) Make server + tunnel auto-start at login
```powershell
.\scripts\install_autostart.ps1
Start-ScheduledTask -TaskName AI-Daily-Server   # start now, no logout needed
```

### c) Build the APK against the permanent URL (once)
PWABuilder (or Bubblewrap) using `https://yourname.ngrok-free.app`. This APK
keeps working across reboots.

Now you have: **AI-Daily** (7am data refresh + push) and **AI-Daily-Server**
(always-on app + tunnel) — both auto-running. PC on at 7am + Ollama = daily,
hands-off.

## Requirements recap
- PC powered on at 7am with **Ollama** running (for the daily refresh).
- The **server + tunnel** running (step 1) for the app to load and push to send.
- Tap **🔔 Alerts** once per device to subscribe.
