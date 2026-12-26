# Paid-Client Agency Workflow (`v8.0.0`)

> [!IMPORTANT]
> **AI Connection Required for Best Client Quality:**
> Before producing client videos, connect either an **AI coding agent** (**Antigravity** recommended) **or** free AI API keys in gitignored `clients/.ovs_ai_config.json` (**Google Gemini Free** for script + Vision QA, **NVIDIA NIM** / **Groq** / **OpenRouter `:free`** fallback). Client videos, logos, brand profiles, and keys stay strictly local inside gitignored `clients/`.

Use this repeatable checklist for every paying business video — keeping all client files strictly private inside gitignored `clients/`, `01_raw_uploads/`, and `deliveries/`.

## 1. Onboard Client (1 Minute, Reused Forever)
```bash
python ovs.py client init acme_cafe --name "Acme Cafe" --preset food_beverage --accent "#d9a441" --cta "ORDER NOW"
```
Drop their light/dark logos into `clients/acme_cafe/assets/`.

## 2. Fast Editing Proxy (For Heavy 4K Client Raw Footage)
```bash
python ovs.py proxy --input "01_raw_uploads/acme_01/1.mp4" --out "03_analysis_and_scripts/acme_01/proxy_720p.mp4"
```
Uses Intel Quick Sync (`h264_qsv`) / NVIDIA NVENC / Apple VideoToolbox automatically when available.

## 3. Build Film or Converting Ads
- **Brand Film / Reel:** `python ovs.py edit acme_01 --preset food_beverage --aspect 9:16`
- **Multi-Format A/B Ads:** `python ovs.py ad-make acme_01 --blueprint local_walkthrough_promo --formats 9:16,1:1,16:9 --variants 2`
- **4K / 60p Final Master:** `python ovs.py export-master --input in.mp4 --out master_4k.mp4 --res 4k --fps 60 --profile master_hevc10 --denoise`

## 4. Protected Client Review Draft (Watermark + Timecode)
```bash
python ovs.py draft-review --input master.mp4 --out "06_previews/acme_01_DRAFT_v1.mp4" --text "DRAFT — APPROVAL COPY"
```
Track exact timestamped feedback:
```bash
python ovs.py revisions add acme_01 "00:12 tighten intro cut"
python ovs.py revisions list acme_01
python ovs.py revisions done acme_01 1
```

## 5. One-Command Paid Final Delivery ZIP
```bash
python ovs.py deliver --client "Acme Cafe" --project "Promo_01" --video master_4k.mp4 --title "FRESH ROAST" --srt captions.srt --ad-copy ad_copy.txt
```
Creates `deliveries/Acme_Cafe_Promo_01_DELIVERY.zip` containing:
1. Approved master MP4
2. Auto-picked sharpest **16:9 YouTube thumbnail** & **9:16 Reel cover**
3. **Reels/Shorts/TikTok UI safe-zone proof** (`04_SAFEZONE_PROOF.png`)
4. **Broadcast Color Scopes** (`05_COLOR_SCOPES.png`)
5. **Automated QA Report** (`06_QA_REPORT.md` — loudness, freeze check, codecs)
6. **License Manifest** (`07_LICENSE_MANIFEST.txt` — copyright safety record)
7. **Delivery Summary Sheet** (`08_DELIVERY_SUMMARY.md`)
8. Optional `09_CAPTIONS.srt` & `10_AD_COPY.txt`
