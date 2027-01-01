# Open Video Studio (`AiVideo-`) — v9.0 GitHub Update

## New Agent Skills & Tools
- **`skills/video-use` + `skills/video-use-manim`** (`browser-use/video-use`, MIT): Drop raw talking-head or interview footage into a folder to auto-remove filler words/silences, pick best takes, add 30ms audio fades, burn captions, and self-evaluate every cut boundary.
- **`skills/rea-video` + `tools/rea-video`** (`JuneYaooo/rea-video`, Apache-2.0): Reverse-engineer any reference video shot-by-shot into `VIDEO.md` + `report.html` for recreating winning pacing, transitions, and camera language.
- **`skills/lemo-opuscar`** (`lemomo-ai/lemo-opuscar`, MIT code / CC BY-NC 4.0 docs): Code-based filmmaking style toolbox with 99+ styles (Exploded Teardown, Swiss Motion Graphics, documentaries, painterly looks) and a custom brand-style builder. *See `LICENSE_AUDIT.md` before commercial use.*

## Wave 1 Reusable Asset Packs (`assets/`) — 100% Commercial-Safe
- **`assets/audio/sfx/`**: 12 normalized 48kHz stereo WAV SFX (whooshes, sub-drop impact, riser, UI clicks/pops, glass ping, metallic shimmer, shutter, glitch zap, chime, dark room tone).
- **`assets/audio/bgm/`**: 3 seamless-loop royalty-free BGM beds (industrial pulse 120 BPM, minimal tech 105 BPM, upbeat reel groove 124 BPM).
- **`assets/luts/`**: 8 production 17x17x17 `.cube` 3D LUTs ready for FFmpeg `lut3d`, DaVinci Resolve, and Premiere.
- **`assets/overlays/`**: 35mm film grain, 9:16 & 16:9 cinema vignettes, warm gold & cyan industrial light leaks.
- **`assets/transitions/`**: FFmpeg `xfade` + SFX presets JSON and HyperFrames CSS motivated transitions.
- **`assets/safe-zones/`**: 9:16 Reels/Shorts/TikTok & 16:9 YouTube safe-zone guides (PNG + SVG).
- **`assets/svg-icons/`**: 16 crisp vector icons for callouts, badges, and CTAs.
- **`assets/elements/`**: 5 drop-in HyperFrames HTML motion components (lower third, KPI stat card, CTA pill, price-slash offer, 5-star social proof bar).
- **`assets/ads-kit/`**: Performance Ad & UGC beat sheet + English/Hinglish hook & CTA bank.
- **`assets/broll/`**: `fetch_broll.py` CLI for commercial-safe Pexels B-roll into 6 categorized folders with auto-attribution.
- **`assets/templates/`**: 6 Swap-JSON niche templates (`industrial_product_reel`, `performance_ad_15s`, `founder_talking_head`, `festive_brand_greeting`, `saas_feature_launch`, `explainer_teardown`).
- **`assets/brands/`**: Pre-configured reusable `_template_brand/brand.json` starter kit (keep private client brand profiles local under `clients/`).
