## What's New in v9.0

### New Production Skills
- **Raw Footage Auto-Editor (`skills/video-use`)**: Word-level transcript editing, filler-word removal, take selection, 30ms anti-pop fades, and automated cut QA.
- **Reference Video Reverse-Engineering (`skills/rea-video`)**: Decompose any winning ad or reel into `VIDEO.md` shot sheets and remake blueprints.
- **Code-Rendered Film Styles (`skills/lemo-opuscar`)**: 99+ stylized HTML/WebGL film styles (non-commercial docs license; see `LICENSE_AUDIT.md`).

### Built-In Commercial-Safe Asset Vault (`assets/`)
Every project now has instant access to `assets/MANIFEST.json`: 12 SFX, 3 BGM beds, 8 `.cube` 3D LUTs, 35mm grain & light-leak overlays, FFmpeg + CSS motivated transitions, 9:16 & 16:9 safe zones, 16 SVG icons, 5 HyperFrames motion elements, a Performance Ads/UGC kit, a 6-category B-roll fetcher (`assets/broll/fetch_broll.py`), 6 Swap-JSON templates, and client brand vaults under `assets/brands/`.

### Quick Setup
```bash
# 1. Apply update into your local AiVideo- clone & sync Antigravity skills
./apply_github_update.sh /path/to/AiVideo- --commit --push

# 2. Optional: install rea-video CLI & video-use Python deps
pip install -e ./tools/rea-video
pip install -e ./skills/video-use
```
