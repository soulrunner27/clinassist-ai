# ClinAssist AI - automatic offline-AI setup (runs during installation; safe to re-run).
#
# 1. Checks internet and free disk space.
# 2. Installs Ollama silently if it is missing (official installer from ollama.com).
# 3. Applies the privacy settings this app needs (local-only, Ollama cloud off).
# 4. Starts Ollama and downloads the medical model (medgemma2:e4b, about 6 GB),
#    retrying automatically if the connection drops (downloads resume).
#
# No questions are asked. Everything is logged to %LOCALAPPDATA%\ClinAssistAI\logs\setup.log.

param(
    [string]$Model = "medgemma2:e4b",
    [switch]$NoPause
)

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$Host.UI.RawUI.WindowTitle = "ClinAssist AI - setting up the offline AI (please keep this window open)"

$LogDir = Join-Path $env:LOCALAPPDATA "ClinAssistAI\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "setup.log"
$OllamaDir = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
$OllamaExe = Join-Path $OllamaDir "ollama.exe"
$Api = "http://127.0.0.1:11434"

function Write-Step([string]$msg, [string]$color = "Cyan") {
    $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg
    Write-Host $line -ForegroundColor $color
    Add-Content -Path $Log -Value $line -Encoding UTF8
}

function Test-Api {
    try { Invoke-RestMethod "$Api/api/version" -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

function Finish([int]$code, [string]$msg) {
    if ($code -eq 0) { Write-Step $msg "Green" } else { Write-Step $msg "Yellow" }
    if (-not $NoPause) {
        Write-Host ""
        Write-Host "This window will close by itself in 20 seconds." -ForegroundColor Gray
        Start-Sleep -Seconds 20
    }
    exit $code
}

Write-Host ""
Write-Host "  ClinAssist AI - Offline AI setup" -ForegroundColor White
Write-Host "  ---------------------------------" -ForegroundColor White
Write-Host "  This installs the free, private AI engine (Ollama) and the medical model."
Write-Host "  Patient data never leaves this computer. Please keep this window open."
Write-Host ""
Write-Step "Setup started (model: $Model)"

# --- 1. Disk space and internet ---------------------------------------------
$drive = Get-PSDrive -Name ($env:LOCALAPPDATA.Substring(0, 1))
$freeGb = [math]::Round($drive.Free / 1GB, 1)
Write-Step "Free disk space: $freeGb GB"
if ($freeGb -lt 12) {
    Finish 2 "Not enough free disk space (need about 12 GB, have $freeGb GB). Free some space, then run 'ClinAssist AI - Repair AI setup' from the Start menu."
}

$online = $false
foreach ($i in 1..3) {
    try { Invoke-WebRequest "https://ollama.com" -UseBasicParsing -Method Head -TimeoutSec 10 | Out-Null; $online = $true; break }
    catch { Start-Sleep -Seconds 5 }
}

# --- 2. Install Ollama if missing --------------------------------------------
$haveOllama = (Test-Path $OllamaExe) -or [bool](Get-Command ollama -ErrorAction SilentlyContinue)
if (-not $haveOllama) {
    if (-not $online) {
        Finish 3 "No internet connection. Connect to the internet, then run 'ClinAssist AI - Repair AI setup' from the Start menu."
    }
    Write-Step "Downloading the Ollama AI engine (about 2 GB)..."
    $setup = Join-Path $env:TEMP "OllamaSetup.exe"
    $ok = $false
    foreach ($attempt in 1..3) {
        & curl.exe -L --fail --retry 5 --retry-delay 5 -C - -# -o $setup "https://ollama.com/download/OllamaSetup.exe"
        if ($LASTEXITCODE -eq 0 -and (Test-Path $setup) -and (Get-Item $setup).Length -gt 50MB) { $ok = $true; break }
        Write-Step "Download interrupted - retrying ($attempt/3)..." "Yellow"
        Start-Sleep -Seconds 10
    }
    if (-not $ok) { Finish 4 "Could not download Ollama. Check the internet, then run 'ClinAssist AI - Repair AI setup' from the Start menu." }
    $sig = Get-AuthenticodeSignature $setup
    Write-Step ("Installer signature: {0} ({1})" -f $sig.Status, $sig.SignerCertificate.Subject)
    if ($sig.Status -ne "Valid") {
        Remove-Item $setup -Force -ErrorAction SilentlyContinue
        Finish 5 "The downloaded Ollama installer is not validly signed, so it was NOT run (safety check). Please try again later."
    }
    Write-Step "Installing Ollama silently..."
    $p = Start-Process $setup -ArgumentList "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES" -PassThru -Wait
    Write-Step "Ollama installer finished (exit code $($p.ExitCode))."
    Remove-Item $setup -Force -ErrorAction SilentlyContinue
} else {
    Write-Step "Ollama is already installed."
}
if (-not (Test-Path $OllamaExe)) {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { $OllamaExe = $cmd.Source } else { Finish 6 "Ollama did not install correctly. Please run 'ClinAssist AI - Repair AI setup' from the Start menu." }
}

# --- 3. Privacy settings (current user only) ---------------------------------
$settings = @{ OLLAMA_HOST = "127.0.0.1:11434"; OLLAMA_NO_CLOUD = "1"; OLLAMA_KEEP_ALIVE = "30m" }
$changed = $false
foreach ($k in $settings.Keys) {
    if ([Environment]::GetEnvironmentVariable($k, "User") -ne $settings[$k]) {
        [Environment]::SetEnvironmentVariable($k, $settings[$k], "User")
        $changed = $true
    }
    Set-Item -Path "Env:$k" -Value $settings[$k]
}
Write-Step "Privacy settings applied: local-only (127.0.0.1), Ollama cloud features off, model kept loaded 30 min."

# --- 4. Start Ollama with those settings --------------------------------------
if ($changed -and (Test-Api)) {
    Write-Step "Restarting Ollama so the new settings take effect..."
    Get-Process "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
}
if (-not (Test-Api)) {
    $tray = Join-Path $OllamaDir "ollama app.exe"
    if (Test-Path $tray) { Start-Process $tray } else { Start-Process $OllamaExe -ArgumentList "serve" -WindowStyle Hidden }
    foreach ($i in 1..60) { if (Test-Api) { break }; Start-Sleep -Seconds 2 }
}
if (-not (Test-Api)) {
    Start-Process $OllamaExe -ArgumentList "serve" -WindowStyle Hidden
    foreach ($i in 1..30) { if (Test-Api) { break }; Start-Sleep -Seconds 2 }
}
if (-not (Test-Api)) { Finish 7 "Ollama did not start. Restart the computer, then run 'ClinAssist AI - Repair AI setup' from the Start menu." }
Write-Step "Ollama is running on this computer only."

# --- 5. Download the medical model -------------------------------------------
$have = $false
try { $have = [bool]((Invoke-RestMethod "$Api/api/tags" -TimeoutSec 10).models | Where-Object { $_.name -eq $Model }) } catch { }
if ($have) {
    Write-Step "The medical model $Model is already downloaded."
} else {
    if (-not $online) { Finish 3 "No internet connection for the model download. Connect, then run 'ClinAssist AI - Repair AI setup' from the Start menu." }
    Write-Step "Downloading the medical model $Model (about 6 GB). This can take 10-60 minutes..."
    $ok = $false
    foreach ($attempt in 1..5) {
        & $OllamaExe pull $Model
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
        Write-Step "Download interrupted - resuming automatically ($attempt/5)..." "Yellow"
        Start-Sleep -Seconds 15
    }
    if (-not $ok) { Finish 8 "The model download did not finish. It will resume where it stopped: run 'ClinAssist AI - Repair AI setup' from the Start menu." }
}

Finish 0 "All done. ClinAssist AI is ready to use - fully offline from now on."
