<#
.SYNOPSIS
  Open Video Studio v3.3.0 — Lightweight, Modular Windows Installer (zero paid APIs, idempotent).
.DESCRIPTION
  Default install is fast and small: FFmpeg, Python, Node/HyperFrames, requirements-core.txt,
  and lightweight offline speech/face models (RNNoise + YuNet).
  Add optional feature flags only for the tools you actually need — or -WithAll for everything.
#>
param(
  [switch]$WithTranscribe,
  [switch]$WithCutout,
  [switch]$WithAudio,
  [switch]$WithGraphics,
  [switch]$WithNle,
  [switch]$WithStems,
  [switch]$WithVad,
  [switch]$WithQualityAI,
  [switch]$WithAll,
  [switch]$SkipDownloads,
  [switch]$Minimal,
  [switch]$CheckOnly
)

if ($WithAll) {
  $WithTranscribe = $true
  $WithCutout = $true
  $WithAudio = $true
  $WithGraphics = $true
  $WithNle = $true
}

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Test-Tool($Name, $Fallbacks = @()) {
  if (Get-Command $Name -ErrorAction SilentlyContinue) { return $true }
  foreach ($f in $Fallbacks) { if (Test-Path $f) { return $true } }
  return $false
}

function Install-WingetPkg($Label, $Id, $CheckCmd, $Fallbacks = @()) {
  if (Test-Tool $CheckCmd $Fallbacks) {
    Write-Host "[SKIP] $Label already installed." -ForegroundColor Green
    return
  }
  if ($CheckOnly) {
    Write-Host "[MISS] $Label ($Id) would be installed." -ForegroundColor Yellow
    return
  }
  Write-Host "[INST] Installing $Label ($Id)..." -ForegroundColor Cyan
  winget install --id $Id -e --accept-source-agreements --accept-package-agreements --silent
  if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] $Label did not complete (UAC canceled or winget error $LASTEXITCODE). You can retry later." -ForegroundColor Yellow
  }
}

Write-Host "`n=== Open Video Studio v3.3.0 — Windows Installer ===" -ForegroundColor Cyan
Write-Host "Repo: $RepoRoot"
if ($CheckOnly) { Write-Host "Mode: CHECK ONLY (no changes will be made)`n" -ForegroundColor Yellow }

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
  Write-Host "[ERROR] winget is required. Install 'App Installer' from the Microsoft Store first." -ForegroundColor Red
  exit 1
}

# Step 1: Core CLI binaries (always lightweight)
Install-WingetPkg "FFmpeg (full build)" "Gyan.FFmpeg" "ffmpeg"
Install-WingetPkg "Python 3.12" "Python.Python.3.12" "python"
Install-WingetPkg "Node.js LTS" "OpenJS.NodeJS.LTS" "node"

# Optional heavy desktop graphics tools
if ($WithGraphics -and -not $Minimal) {
  Install-WingetPkg "Blender 3D" "BlenderFoundation.Blender" "blender" @("C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")
  Install-WingetPkg "ImageMagick" "ImageMagick.ImageMagick" "magick"
  Install-WingetPkg "Inkscape" "Inkscape.Inkscape" "inkscape" @("C:\Program Files\Inkscape\bin\inkscape.exe")
  Install-WingetPkg "yt-dlp" "yt-dlp.yt-dlp" "yt-dlp"
}

if ($WithNle) {
  Install-WingetPkg "Kdenlive NLE" "KDE.Kdenlive" "kdenlive" @(
    "$env:LOCALAPPDATA\Programs\Kdenlive\bin\kdenlive.exe",
    "C:\Program Files\Kdenlive\bin\kdenlive.exe"
  )
  Install-WingetPkg "Audacity" "Audacity.Audacity" "audacity" @(
    "C:\Program Files\Audacity 4\bin\Audacity4.exe",
    "C:\Program Files\Audacity\Audacity.exe"
  )
}

# Refresh PATH in current shell
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

# Step 2: HyperFrames CLI (global npm)
if (Test-Tool "hyperframes") {
  Write-Host "[SKIP] HyperFrames CLI already installed." -ForegroundColor Green
} elseif ($CheckOnly) {
  Write-Host "[MISS] HyperFrames CLI would be installed via npm." -ForegroundColor Yellow
} elseif (Test-Tool "npm") {
  Write-Host "[INST] Installing HyperFrames CLI..." -ForegroundColor Cyan
  npm install -g hyperframes
}

# Step 3: Isolated Python venv + modular requirements
$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not $CheckOnly) {
  if (-not (Test-Path $VenvPy)) {
    Write-Host "[INST] Creating isolated Python .venv..." -ForegroundColor Cyan
    python -m venv (Join-Path $RepoRoot ".venv")
  }
  Write-Host "[INST] Installing core Python dependencies (requirements-core.txt)..." -ForegroundColor Cyan
  & $VenvPy -m pip install --upgrade pip
  & $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements-core.txt")
  if ($WithTranscribe) { & $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements-transcribe.txt") }
  if ($WithCutout)     { & $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements-cutout.txt") }
  if ($WithAudio)      { & $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements-audio.txt") }
  if ($WithStems)      { & $VenvPy -m pip install "demucs>=4.0.1" }
  if ($WithVad)        { & $VenvPy -m pip install "silero-vad>=5.1" }
}

# Step 4: Scaffold clean client-first folders (NO root 01..07 clutter!)
if (-not $CheckOnly) {
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "clients") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "assets\models") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "assets\hdri") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "assets\audio\music") | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "assets\audio\sfx") | Out-Null
  & $VenvPy (Join-Path $RepoRoot "src\agency\brand_kit.py") init template_client --name "Template Client" --preset general_clean

  # Step 5: Auto-fetch CC0 models (lightweight by default; HDRIs only with -WithGraphics)
  if (-not $SkipDownloads) {
    $dlArgs = @()
    if (-not $WithGraphics) { $dlArgs += "--minimal" }
    & $VenvPy (Join-Path $RepoRoot "src\core\download_assets.py") @dlArgs
  }
}

# Step 6: Optional device-aware AI quality tools
if ($WithQualityAI -and -not $CheckOnly) {
  & (Join-Path $RepoRoot "install\install_ai_quality.ps1")
}

# Step 7: Doctor verification
$DocPy = if (Test-Path $VenvPy) { $VenvPy } else { "python" }
& $DocPy (Join-Path $RepoRoot "src\core\doctor.py") $(if ($CheckOnly) { "--no-write-profile" })
Write-Host "`nDone! Optional extras: -WithTranscribe -WithCutout -WithAudio -WithGraphics -WithNle -WithAll" -ForegroundColor Green
