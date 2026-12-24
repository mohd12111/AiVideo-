<#
.SYNOPSIS
  Open Video Studio — One-Command Windows Installer (zero paid APIs, idempotent).
.DESCRIPTION
  Checks existing tools, installs missing free open-source video editing tools via winget/npm/pip,
  creates an isolated Python venv (.venv), downloads CC0 models & studio HDRIs, scaffolds blank
  workspace folders, and runs scripts/doctor.py.
.PARAMETER Minimal
  Install only core editing engine (FFmpeg, Python, Node, HyperFrames, CC0 speech/face models).
.PARAMETER WithNle
  Also install Kdenlive and Audacity for manual NLE & waveform audio mastering.
.PARAMETER WithStems
  Also install demucs (audio vocal/music separation).
.PARAMETER WithVad
  Also install silero-vad (neural voice-activity detection).
.PARAMETER CheckOnly
  Audit existing tools without installing or modifying anything.
#>
param(
  [switch]$Minimal,
  [switch]$WithNle,
  [switch]$WithStems,
  [switch]$WithVad,
  [switch]$WithQualityAI,
  [switch]$CheckOnly
)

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

Write-Host "`n=== Open Video Studio — Windows Installer ===" -ForegroundColor Cyan
Write-Host "Repo: $RepoRoot"
if ($CheckOnly) { Write-Host "Mode: CHECK ONLY (no changes will be made)`n" -ForegroundColor Yellow }

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
  Write-Host "[ERROR] winget is required. Install 'App Installer' from the Microsoft Store first." -ForegroundColor Red
  exit 1
}

# Step 1: Core CLI binaries
Install-WingetPkg "FFmpeg (full build)" "Gyan.FFmpeg" "ffmpeg"
Install-WingetPkg "Python 3.12" "Python.Python.3.12" "python"
Install-WingetPkg "Node.js LTS" "OpenJS.NodeJS.LTS" "node"

if (-not $Minimal) {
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

# Step 3: Isolated Python venv + dependencies
$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not $CheckOnly) {
  if (-not (Test-Path $VenvPy)) {
    Write-Host "[INST] Creating isolated Python .venv..." -ForegroundColor Cyan
    python -m venv (Join-Path $RepoRoot ".venv")
  }
  Write-Host "[INST] Installing core Python dependencies..." -ForegroundColor Cyan
  & $VenvPy -m pip install --upgrade pip
  & $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements.txt")
  if ($WithStems) { & $VenvPy -m pip install "demucs>=4.0.1" }
  if ($WithVad)   { & $VenvPy -m pip install "silero-vad>=5.1" }
}

# Step 4: Scaffold blank working folders
$folders = @(
  "01_raw_uploads\video_01",
  "02_merged_rough_cuts",
  "03_analysis_and_scripts",
  "04_assets_and_elements\audio\music",
  "04_assets_and_elements\audio\sfx",
  "04_assets_and_elements\broll",
  "04_assets_and_elements\hdri",
  "04_assets_and_elements\models",
  "04_assets_and_elements\models_3d",
  "05_project_scenes",
  "06_previews",
  "07_final_exports"
)
if (-not $CheckOnly) {
  foreach ($f in $folders) { New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot $f) | Out-Null }
  Copy-Item -Force "$RepoRoot\workspace_template\01_raw_uploads\brief.template.json" "$RepoRoot\01_raw_uploads\brief.template.json" -ErrorAction SilentlyContinue
  Copy-Item -Force "$RepoRoot\workspace_template\01_raw_uploads\README.md" "$RepoRoot\01_raw_uploads\README.md" -ErrorAction SilentlyContinue

  # Step 5: Auto-fetch CC0 models & HDRIs
  $dlArgs = @()
  if ($Minimal) { $dlArgs += "--minimal" }
  & $VenvPy (Join-Path $RepoRoot "src\core\download_assets.py") @dlArgs
}

# Step 6: Optional device-aware AI quality tools (Real-ESRGAN / RIFE if GPU/Vulkan supports it)
if ($WithQualityAI -and -not $CheckOnly) {
  & (Join-Path $RepoRoot "install\install_ai_quality.ps1")
}

# Step 7: Doctor verification
$DocPy = if (Test-Path $VenvPy) { $VenvPy } else { "python" }
& $DocPy (Join-Path $RepoRoot "src\core\doctor.py") $(if ($CheckOnly) { "--no-write-profile" })
Write-Host "`nDone! Drop clips into 01_raw_uploads\video_01\ and double-click Start_Video_Studio.bat." -ForegroundColor Green
