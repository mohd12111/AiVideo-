<#
.SYNOPSIS
  Device-aware optional AI Video Quality & Hardware Encoder installer (Windows).
  Inspects THIS device's GPU/Vulkan/CUDA capability first, then installs ONLY what is
  compatible and prints exact recommendations (never crashes on older GPUs/drivers).
#>
param(
  [switch]$ProbeOnly
)

$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ToolsDir = Join-Path $RepoRoot "04_assets_and_elements\tools_ai"
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null

Write-Host "`n=== Open Video Studio — Device-Aware AI Quality Setup ===" -ForegroundColor Cyan

# 1. Detect GPU & hardware capabilities
$gpuName = (Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)
$hasNvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
$hasVulkan = [bool](Get-Command vulkaninfo -ErrorAction SilentlyContinue)
if (-not $hasVulkan -and (Test-Path "$env:WINDIR\System32\vulkan-1.dll")) { $hasVulkan = $true }

Write-Host "Detected GPU : $gpuName"
Write-Host "NVIDIA CUDA  : $hasNvidia"
Write-Host "Vulkan DLL   : $hasVulkan"

# 2. Live-probe FFmpeg hardware encoders on THIS PC
$hwOk = @()
foreach ($enc in @("h264_nvenc","hevc_nvenc","av1_nvenc","h264_qsv","hevc_qsv","h264_amf","hevc_amf")) {
  & ffmpeg -y -hide_banner -loglevel error -f lavfi -i "testsrc=size=320x180:rate=30:duration=0.2" -c:v $enc -f null - 2>$null
  if ($LASTEXITCODE -eq 0) { $hwOk += $enc }
}
Write-Host ("Working HW Encoders: " + $(if ($hwOk.Count) { $hwOk -join ", " } else { "CPU only (libx264/libx265/libsvtav1)" })) -ForegroundColor Green

if ($ProbeOnly) {
  Write-Host "`n[PROBE ONLY] No downloads performed." -ForegroundColor Yellow
  exit 0
}

# 3. Install portable Real-ESRGAN + RIFE ncnn-vulkan ONLY if Vulkan GPU is present
if ($hasNvidia -or ($hasVulkan -and $gpuName -notmatch "HD Graphics 6[0-9]{2}|Basic Display")) {
  $downloads = @(
    @{
      name = "Real-ESRGAN ncnn-vulkan (AI 4K Upscaler)"
      url  = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip"
      zip  = Join-Path $ToolsDir "realesrgan.zip"
      dir  = Join-Path $ToolsDir "realesrgan"
    },
    @{
      name = "RIFE ncnn-vulkan (AI 60/120fps Interpolator)"
      url  = "https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-windows.zip"
      zip  = Join-Path $ToolsDir "rife.zip"
      dir  = Join-Path $ToolsDir "rife"
    }
  )
  foreach ($d in $downloads) {
    if (Test-Path $d.dir) {
      Write-Host "[SKIP] $($d.name) already present." -ForegroundColor Green
      continue
    }
    Write-Host "[DOWN] $($d.name)..." -ForegroundColor Cyan
    try {
      Invoke-WebRequest -Uri $d.url -OutFile $d.zip -UseBasicParsing -TimeoutSec 120
      Expand-Archive -Path $d.zip -DestinationPath $d.dir -Force
      Remove-Item $d.zip -Force
      Write-Host "[OK]   Installed to $($d.dir)" -ForegroundColor Green
    } catch {
      Write-Host "[WARN] Download failed for $($d.name): $($_.Exception.Message)" -ForegroundColor Yellow
    }
  }
} else {
  Write-Host "`n[INFO] This GPU ($gpuName) lacks modern Vulkan/CUDA acceleration." -ForegroundColor Yellow
  Write-Host "       Using FFmpeg CPU/QSV mastering automatically: zscale (spline36) + deband + cas + minterpolate + h264_qsv/libx265 10-bit."
  Write-Host "       (Update your GPU driver if you later want Real-ESRGAN / RIFE Vulkan AI tools.)"
}
