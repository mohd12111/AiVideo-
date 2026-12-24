# Open Video Studio v2.0

**Movie-Level Local Video Editor & Universal Business Ads Studio** — one command installs every free, offline tool you need to turn raw clips **or mixed product photos + videos + logo** into cinema-graded films and high-converting ads, with **zero paid APIs and zero AI tokens**.

Works identically in **PowerShell, Windows CMD, VS Code, Antigravity, Cursor, Git Bash, macOS, and Linux** — or double-click with no terminal at all.

## One-Command Install

| Platform | Command |
| --- | --- |
| **Windows (PowerShell / CMD / Double-click)** | `.\install.bat` *(or `.\install\install.ps1`)* |
| **macOS / Linux / Git Bash** | `chmod +x install/install.sh start_studio.sh && ./install/install.sh` |

Optional flags: `-Minimal` / `--minimal`, `-WithNle` / `--with-nle` (+ Kdenlive & Audacity), `-WithStems` / `--with-stems` (+ `demucs`), `-WithVad` / `--with-vad` (+ `silero-vad`), `-WithQualityAI` / `--with-quality-ai` (device-aware `Real-ESRGAN` / `RIFE` check & install), `-CheckOnly` (Windows audit).

## What's Inside (26 Unified Commands via `python ovs.py`)

### 1. Movie-Level Post-Production
- **Color Science:** Shot-to-shot LAB matching (`color-match`), 35mm optical halation & Pro-Mist bloom with tunable LUT strength (`film-look`), Waveform/Vectorscope/RGB Parade proofs (`scopes`), **8 original `.cube` LUTs** (`neutral_film_balance`, `warm_commercial`, `cool_industrial`, `high_contrast_doc`, `golden_product`, `teal_orange_cinema`, `bleach_bypass`, `kodak_warm_print`).
- **Sound & Motion:** 4-stem cinema audio bus (`cinema-mix`: dialogue, room tone, ducked score, stereo/reverb foley; `-14` / `-16` / `-24 LUFS` targets), optical-flow speed ramps (`speed-ramp`), physical whip/iris/luma transitions (`transition`), **2.5D text-behind-subject parallax** (`parallax`).
- **Story & Theatrical Templates:** 4 `presets/story_arcs/` + 9 HyperFrames templates (`assets/templates/general|cinema|ads`).
- **720p → 4K / 8K & 24p → 60p / 120p Mastering (`export-master` & `vmaf`):** Auto-detects **your** device's best working encoder (NVIDIA `NVENC`, Apple `VideoToolbox`, Intel `QSV`, AMD `AMF`) or falls back cleanly to CPU `libx264` / `libx265 10-bit` / `libsvtav1` / `ProRes 422 HQ` / `DNxHR` with `zscale`, `deband`, `cas`, `hqdn3d`, `minterpolate` & objective **VMAF/SSIM/PSNR** scoring.
- **Automated Broadcast QA Gate:** `qa` scans for loudness/clipping, frozen frames, caption CPS reading speed & specs → outputs `QA_REPORT.md`.

### 2. Universal Business Converting Ads Engine
Drop **mixed photos, videos, logo & `ad_brief.json`** into `01_raw_uploads/my_campaign/` (works even with **photos only**!):
```bash
python ovs.py ad-analyze my_campaign --cutouts
python ovs.py ad-make my_campaign --blueprint product_showcase_offer --formats 9:16,1:1,16:9 --variants 2
```
- Auto-extracts brand colors from your logo/photos, scores every asset for sharpness & exposure, picks the sharpest hero shot for the `0–2 s` hook, builds **A/B hook variants** in **3 formats (`9:16`, `1:1`, `16:9`)** + grounded **`ad_copy.txt`** (zero fabricated claims!).
- **5 direct-response blueprints:** `product_showcase_offer`, `hook_problem_solution_cta`, `social_proof_trust_ad`, `b2b_authority_explainer`, `local_walkthrough_promo`.

### 3. Quick Commands
```bash
python ovs.py doctor                                       # Check tools, GPU auto-profile & filters
python ovs.py download                                     # Fetch CC0 models & 2K HDRIs
python ovs.py edit video_01 --preset industrial_mechanical # Full resumable film/reel pipeline
python ovs.py studio                                       # Launch local Web Studio v2
python ovs.py test                                         # Full compile + synthetic + ad smoke test
python ovs.py hygiene                                      # Privacy, binary & path-leak scan
```

## Documentation
- [Installation Guide](docs/INSTALL.md) · [Quality 4K/60p Guide](docs/QUALITY_GUIDE.md) · [Presets, LUTs & Blueprints](docs/PRESETS.md) · [Hardware Guide](docs/HARDWARE_GUIDE.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Agent Guide](AGENTS.md)

## License
MIT — see [LICENSE](LICENSE). External open-source tools and CC0 assets remain under their own licenses.
