# share.ps1 — run The Irrationality Engine locally and expose a public,
# shareable link via a Cloudflare quick tunnel.
#
# Usage (from the project folder):   .\share.ps1
#
# What it does:
#   1. Starts the Streamlit app on http://localhost:8501 (data persists in
#      data/engine.db on THIS machine — the app must stay running to collect).
#   2. Opens a Cloudflare tunnel and prints a public https://<random>.trycloudflare.com
#      URL. Share that link with participants; it works from anywhere.
#   3. Press Ctrl+C to stop sharing and shut the app down.
#
# Requirements: the .venv is set up (pip install -r requirements.txt) and
# cloudflared is installed (winget install --id Cloudflare.cloudflared).

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

$py = Join-Path $here ".venv\Scripts\python.exe"
$port = 8501

if (-not (Test-Path $py)) {
    Write-Error "Virtualenv not found at $py. Run: py -m venv .venv ; .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

# Locate cloudflared (PATH first, then the default winget install location).
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) {
    Write-Error "cloudflared not found. Install it with: winget install --id Cloudflare.cloudflared"
    exit 1
}

Write-Host "Starting The Irrationality Engine on http://localhost:$port ..." -ForegroundColor Cyan
# --enableCORS/XsrfProtection are disabled so the app works through the tunnel
# proxy. That is safe here: the study is anonymous and has no logins or
# destructive actions, so there is nothing for a cross-site request to abuse.
$st = Start-Process -FilePath $py -PassThru -WindowStyle Hidden -ArgumentList @(
    "-m","streamlit","run","app.py",
    "--server.port",$port,
    "--server.address","0.0.0.0",
    "--server.headless","true",
    "--server.enableCORS","false",
    "--server.enableXsrfProtection","false",
    "--browser.gatherUsageStats","false"
)

# Wait until Streamlit is accepting connections before opening the tunnel.
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest "http://localhost:$port/_stcore/health" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
}
if ($ready) { Write-Host "App is up." -ForegroundColor Green }
else { Write-Warning "App did not report healthy in time; opening the tunnel anyway." }

Write-Host ""
Write-Host "Opening a public Cloudflare tunnel..." -ForegroundColor Green
Write-Host "Look for the https://<something>.trycloudflare.com URL below and share it." -ForegroundColor Yellow
Write-Host "Keep this window open while collecting. Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

try {
    & $cf tunnel --url "http://localhost:$port"
}
finally {
    Write-Host ""
    Write-Host "Shutting down the app..." -ForegroundColor Cyan
    if ($st -and -not $st.HasExited) { Stop-Process -Id $st.Id -Force -ErrorAction SilentlyContinue }
}
