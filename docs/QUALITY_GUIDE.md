# Quality Mastering Guide — 720p to 4K / 8K & 24p to 60p / 120p

`python ovs.py export-master` automatically probes **your** device and picks the best working hardware encoder (`h264_nvenc`, `hevc_nvenc`, `av1_nvenc`, `h264_videotoolbox`, `h264_qsv`, `h264_amf`) or studio-grade CPU mastering encoders (`libx264`, `libx265` 10-bit, `libsvtav1` 10-bit, `prores_ks`, `dnxhd`).

## Resolution & Frame Rate Ladder
| Tier | Vertical (`9:16`) | Horizontal (`16:9`) | Recommended Use |
| --- | --- | --- | --- |
| `720p` | `720×1280` | `1280×720` | Fast previews, WhatsApp |
| `1080p` | `1080×1920` | `1920×1080` | Reels, Shorts, Meta Ads |
| `1440p` (`2k`) | `1440×2560` | `2560×1440` | Crisp YouTube (VP9/AV1) |
| `4k` (`2160p`) | `2160×3840` | `3840×2160` | Flagship 4K masters, TV |
| `8k` (`4320p`) | `4320×7680` | `7680×4320` | Future-proof archive |

Frame rates: `24` (cinema), `30` (standard), `60` (smooth), `120` (slow-mo/ultra-smooth).

## Examples
```bash
# Auto hardware encoder (fast on NVIDIA, Intel QSV, Apple Silicon or AMD!)
python ovs.py export-master --input in.mp4 --out out_1080_60.mp4 --res 1080p --fps 60 --profile auto

# Flagship 4K 60p 10-bit HEVC with deband + CAS sharpen + denoise
python ovs.py export-master --input in.mp4 --out out_4k_60.mp4 --res 4k --fps 60 --profile master_hevc10 --denoise

# True Cinema ProRes 422 HQ mezzanine (.mov)
python ovs.py export-master --input in.mp4 --out master.mov --res 4k --fps 24 --profile cinema_prores

# Objective VMAF / SSIM / PSNR comparison
python ovs.py vmaf --ref source.mp4 --dist out_4k_60.mp4
```

## Optional Device-Aware AI Upscaling & Interpolation (`Real-ESRGAN` / `RIFE`)
Run:
- **Windows:** `.\install\install_ai_quality.ps1` *(or pass `-WithQualityAI` to `install.ps1`)*
- **macOS / Linux:** `./install/install_ai_quality.sh`

It probes your GPU/Vulkan/CUDA first and only installs `Real-ESRGAN` / `RIFE` on compatible hardware — older drivers fall back cleanly to FFmpeg `zscale` + `minterpolate` + `cas` + `deband`.
