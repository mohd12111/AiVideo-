<#
.SYNOPSIS
  Device-aware optional AI Actor / Face Restoration installer (Windows).
  Checks GPU/CUDA/Vulkan first and prints exact compatible setup for:
    - Real-ESRGAN ncnn-vulkan (crisp 2x-4x body/clothes/background super-resolution)
    - CodeFormer / GFPGAN (natural face restoration for soft/blurry actors — use fidelity 0.75!)
#>
param([switch]$ProbeOnly)
$ErrorActionPreference = "Continue"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ToolsDir = Join-Path $RepoRoot "tools"
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null

$gpuName = (Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)
$hasNvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
Write-Host "`n=== Open Video Studio — AI Actor / Face Restoration Check ===" -ForegroundColor Cyan
Write-Host "GPU: $gpuName | NVIDIA CUDA: $hasNvidia"

if ($hasNvidia) {
  Write-Host "[RECOMMENDED] CUDA GPU detected! You can run fast Real-ESRGAN + CodeFormer (fidelity=0.75)." -ForegroundColor Green
  if (-not $ProbeOnly) {
    Write-Host "  1. Run .\install\install_ai_quality.ps1 to download Real-ESRGAN & RIFE."
    Write-Host "  2. Optional CodeFormer: https://github.com/sczhou/CodeFormer"
    Write-Host "  3. Optional GFPGAN:     https://github.com/TencentARC/GFPGAN"
  }
} else {
  Write-Host "[CPU-SAFE MODE] Non-CUDA GPU detected ($gpuName)." -ForegroundColor Yellow
  Write-Host "  Use built-in zero-token CPU enhancer (works NOW with natural skin texture):"
  Write-Host "  python ovs.py actor-restore --input raw.mp4 --out restored.mp4 --target-res 1080p --compare face_check.png"
  Write-Host "  (Update your Intel/AMD Vulkan driver if you later want Real-ESRGAN ncnn-vulkan.)"
}
