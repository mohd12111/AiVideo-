---
name: lighting-relight-depth
description: Diagnose raw video exposure and lighting mood, apply skin-safe relighting presets (backlit recovery, studio key lift, golden rim, chiaroscuro, halation), and add optical subject bokeh or rack-focus pulls.
---

# Lighting, Relight & Optical Depth Playbook

Use this skill whenever raw footage looks too dark, backlit, flat/log, mixed in color temperature, or needs shallow depth-of-field separation.

## 1. Diagnose First (Zero-Token Local Signals)
Run `python ovs.py understand <project> --client <client>` or `python ovs.py plan --video <raw.mp4>`:
- Check `lighting_diagnosis.exposure_zone`:
  - `underexposed` (`luma < 85`) → `studio_key_lift`
  - `backlit_high_contrast` (dark face, bright background) → `backlit_recovery`
  - `flat_log` (`contrast < 26`) → `daylight_commercial` + matching `.cube` LUT
  - `overexposed_bright` (`luma > 185`) → `doc_matte`
  - `warm_balanced` → `golden_rim` | `cool_balanced` → `crisp_tech_desk`

## 2. Apply Relight & Depth Focus
```bash
# List all 12 FFmpeg-native relighting presets
python ovs.py relight --list

# Recover a backlit talking head without blowing out highlights
python ovs.py relight --video raw.mp4 --preset backlit_recovery --out relit.mp4

# Check depth backends (Depth-Anything-V2 / MediaPipe / FFmpeg spatial fallback)
python ovs.py depth-focus --status

# Apply soft subject bokeh or smooth rack-focus pull
python ovs.py depth-focus --video relit.mp4 --mode subject_bokeh --out focused.mp4
python ovs.py depth-focus --video relit.mp4 --mode rack_focus_in --pull-sec 1.4 --out rack.mp4
```

## 3. Skin-Safe Verification Rules
- Always inspect `*_QA_SHEET.jpg` via `read_file` after grading/relighting.
- Keep `grain=0` unless film emulation is explicitly requested.
- Never push skin highlights past clipping or crush shadow detail on dark hair/clothing.
