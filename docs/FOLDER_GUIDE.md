# Folder Structure Guide (`v8.0.0` — Agent-First, Zero Browser UI)

Every CLI command resolves paths strictly through **`src/core/paths.py`** using one canonical client-based layout:

```text
clients/                               # Strictly local & gitignored (never committed!)
  .ovs_ai_config.json                  # Optional free AI API keys (Gemini, NVIDIA, Groq, OpenRouter)
  .ovs_stock_config.json               # Optional stock keys (Coverr, Unsplash; Openverse/Wikimedia/NASA built-in)
  .ovs_stock_cache/                    # 24h local stock response cache
  <client_slug>/
    brand.json                         # Brand name, colors, CTA & business profile
    learned_style.json                 # Extracted LUT, captions, camera, tx, LUFS & BPM
    assets/
      logos/                           # Client logos
      broll/                           # Script-matched B-roll + stock_licenses.json + rejected.json
      style_references/                # Optional reference videos for style-learn
    01_raw_uploads/<episode>/          # Drop raw camera footage, photos, audio & ad_brief.json
    02_auto_workspace/
      merged/<episode>/                # Auto-versioned cuts ({stem}_v{N}_CUT.mp4)
      previews/<episode>/              # Watermarked drafts ({stem}_v{N}_PREVIEW_WM.mp4)
      scenes/<stem>_v{N}_scenes/       # Per-scene clips, thumbnails & scenes_manifest.json
      analysis_and_scripts/<episode>/  # Transcripts, cine scores & QA contact sheets (*_QA_SHEET.jpg)
    03_final_deliveries/<episode>/     # Clean final masters ({stem}_v{N}_FINAL.mp4) + thumbnails/
```

## Quick Commands
```powershell
python ovs.py produce --video "clients/<c>/01_raw_uploads/<ep>/raw.mp4" --prompt "Viral Reel"
python ovs.py style-learn <c>
python ovs.py presets
python ovs.py toolchain
python ovs.py hygiene
```
