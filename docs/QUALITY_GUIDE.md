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

## Low-Quality Actor Restoration & Zoom-Safe Pipeline (`v3.2`)

### The Golden Rule: **Restore → Upscale → THEN Zoom**
Never zoom directly into a soft `480p` or `720p` talking-head clip before restoring it — zooming multiplies compression blocks and eye blur. Always run `audit-source` first, restore/upscale when flagged, and keep punch-in zooms inside the safe ceiling below.

### Max Safe Zoom Ceiling
| Source Resolution | Max Safe Zoom @ `1080p` | Max Safe Zoom @ `4K` | Notes |
| --- | --- | --- | --- |
| `480p` (`480×854`) | `1.00x` *(restore first!)* | `1.00x` *(do NOT linear 4K upscale)* | Ask client for original camera file or run `actor-restore` |
| `720p` (`720×1280`) | `1.00x` | `1.00x` | Keep native/1080p; gentle `actor-restore` helps soft faces |
| `1080p` (`1080×1920`) | `1.12x` | `1.00x` | Subtle punch-ins only |
| `4K` (`2160×3840`) | `2.24x` | `1.10x` | Crisp reframing & punch-ins safe |

### Commands
```bash
# 1. Pre-edit quality gate (checks resolution, bitrate, FPS, sharpness & face sharpness)
python ovs.py audit-source raw_actor.mp4 --target-res 1080p --target-fps 30

# 2. Face-masked zoom-safe actor restoration (natural CPU mode works on every PC)
python ovs.py actor-restore --input raw_actor.mp4 --out actor_restored.mp4 --target-res 1080p --strength 0.75 --compare face_check.png

# 3. Optional AI mode (when Real-ESRGAN / CodeFormer is installed in tools/)
python ovs.py actor-restore --input raw_actor.mp4 --out actor_restored.mp4 --target-res 1080p --mode ai_restore
```

### Device-Aware Face Restore Installer (`CodeFormer` / `GFPGAN` / `Real-ESRGAN`)
- **Windows:** `.\install\install_face_restore.ps1` *(add `-ProbeOnly` to inspect GPU/CUDA first)*
- **macOS / Linux:** `./install/install_face_restore.sh`

### Client Shoot Quality Card (Send Before Recording)
1. **Camera setting:** Record `1080p` or `4K` at `30 fps` (or `60 fps` for smooth motion) — rear camera preferred over selfie camera.
2. **Transfer method:** Send raw files via **Google Drive**, **WeTransfer**, or **WhatsApp → Document** *(never send as normal WhatsApp Video — it crushes `1080p`/`4K` down to blurry `480p`!)*.
3. **Lighting & lock:** Face a soft window/key light, clean the lens, and tap-hold to lock focus & exposure on the speaker's face.
4. **Audio:** Record in a quiet room with a clip-on mic ~15 cm from the chin.

## Clarity-First Normal Edit Flow (`v3.3.0`)
```bash
# 1. Pinpoint where softness starts (raw -> merged -> final)
python ovs.py trace-quality --raw raw.mp4 --merged merged.mp4 --final final.mp4 --compare trace_check.png

# 2. Fast 3-second gentle clarity preview BEFORE rendering the full video
python ovs.py polish merged.mp4 preview_3s.mp4 --clarity 0.14 --preview-sec 3 --compare polish_check.png

# 3. Automated QA report with visible sharpness retention % + BEFORE_AFTER_CLARITY.png
python ovs.py qa --video final.mp4 --ref raw.mp4 --out-dir qa_out
```
- **Defaults protect sharpness:** `video_pipeline.py` keeps native/4K previews (use `--fast-preview` for 720p drafts), preserves source FPS, sets grain to `0`, and refuses to silently upscale weak footage (`--allow-upscale` opt-in).
