---
name: ffmpeg-transitions-pack
description: Complete MIT-safe FFmpeg xfade transitions & editorial cut reference (36+ transitions across whips, wipes, slides, iris reveals, J/L cuts, and film burns).
---

# FFmpeg Transitions Pack (`36+` Styles)

Open Video Studio's `TRANSITION_STYLES` catalog (`src/core/creative_presets.py`) maps directly to FFmpeg `xfade` filters and editorial audio-lead cuts:

## 1. Editorial & Audio-Lead (Default for Human Feel)
- `hard_cut` — Instant frame cut on speech pause or physical action snap (`ovs.py action-snap`).
- `j_cut_lead` / `l_cut_trail` — Audio overlaps picture by `0.25s–0.45s` so cuts feel invisible.
- `dissolve` (`fade`, `0.28s–0.35s`) — Clean editorial breath between sections.

## 2. Directional Whips & Slides
- `whip_left` (`smoothleft`), `whip_right` (`smoothright`), `whip_up` (`smoothup`), `whip_down` (`smoothdown`)
- `slide_left` (`slideleft`), `slide_right` (`slideright`), `slide_up` (`slideup`), `slide_down` (`slidedown`)
- `wipe_left` / `wipe_right` / `wipe_up` / `wipe_down`
- `cover_left` / `cover_right` / `reveal_left` / `reveal_right`

## 3. Optical, Iris & Stylized Pivots
- `circle_open` (`circleopen`) — Great for shifting from a dark warning scene to an optimistic invitation/solution.
- `circle_close` (`circleclose`), `circle_crop` (`circlecrop`), `radial_wipe` (`radial`)
- `diag_wipe` (`diagtl`), `diag_tr` (`diagtr`), `squeeze_h` (`squeezeh`), `squeeze_v` (`squeezev`)
- `luma_fade` (`fadeblack`), `film_burn` (`fadewhite`), `fade_grays` (`fadegrays`)
- `zoom_in` (`zoomin`), `pixelize` (`pixelize`), `hl_wind` (`hlwind`), `hr_wind` (`hrwind`)

## Rule of Restraint
Pick **1 primary cut rhythm + 1 pivot transition** per video — never cycle random transitions on every beat.
