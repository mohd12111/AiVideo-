# Creative Toolkit Guide (`v3.4.0`)

Everything in Open Video Studio's creative suite runs **100% locally, zero AI tokens, zero cloud APIs**, using the canonical `clients/` layout and **4K/native FPS defaults**.

## 1. Built-In Video, Content Type & Script Intelligence
```bash
python ovs.py understand promo_01 --client acme_cafe
python ovs.py script-plan promo_01 --client acme_cafe --script script.txt
```
- Detects **10 Video Types** (`talking_head`, `presenter_product_demo`, `broll_montage`, `photo_slideshow_ad`, `screen_tutorial`, `interview_duo`, `unboxing_reveal`, `testimonial_review`, `event_recap`, `behind_the_scenes`) and **10 Content Types** (`educational_explainer`, `converting_ad_offer`, `brand_film_story`, `mini_documentary`, `product_showcase`, `founder_update`, `local_business_promo`, `how_to_tutorial`, `testimonial_proof`, `announcement_launch`).
- Segments scripts into beats (`hook`, `problem`, `context`, `demo_steps`, `benefit`, `proof`, `offer`, `cta`), flags weak hooks, filler words, WPM pace, and missing CTAs, extracts **only real spoken/written numbers**, matches B-roll filenames inside `clients/<client>/assets/`, and writes editable `edit_plan.json` + `EDIT_PLAN.md`.

## 2. 8 Modern 4K Caption & Subtitle Styles (`ovs.py captions`)
`editorial_frameless` *(default)* · `cinema_subtitle` · `bold_creator` · `karaoke_highlight` · `minimal_mono` · `split_accent` · `typewriter_doc` · `stacked_punch`
```bash
python ovs.py captions --transcript transcript.json --out captions.html --ass-out captions.ass --style editorial_frameless --res 4k --aspect 9:16 --safe-zones safe_zones.json
```

## 3. 18 Audio-Preserving 4K/60p Cinema Transitions (`ovs.py transition`)
- **Motion:** `whip_left`, `whip_right`, `whip_up`, `whip_down`
- **Optical:** `dissolve`, `luma_fade`, `film_burn`, `exposure_dip`, `distance_soft`
- **Camera:** `zoom_in`, `squeeze_h`, `squeeze_v`
- **Reveal:** `iris_circle`, `iris_close`, `wipe_diag`, `radial_sweep`, `shutter_split`, `slide_left`
```bash
python ovs.py transition --a c1.mp4 --b c2.mp4 --type whip_left --out joined.mp4
python ovs.py transition --sequence a.mp4,b.mp4,c.mp4 --type dissolve --out timeline.mp4
```
Preserves source FPS, 4K CRF 10 quality, stereo `acrossfade`, and optional `-22 dB` foley SFX (`--no-sfx` to disable).

## 4. 12 Reusable 4K On-Screen Elements (`ovs.py element`)
`callout_pin` · `chapter_pill` · `progress_bar` · `lower_third_editorial` · `spec_strip` · `stat_counter` · `before_after_slider` · `step_tracker` · `quote_pull` · `trust_row` · `logo_bug` · `price_anchor`
```bash
python ovs.py element --type chapter_pill --index 01 --title "OVERVIEW" --out ch1.html --res 4k
```

## 5. Camera Motion & 4K Parallax (`ovs.py animate` / `parallax`)
- FX: `slow_push` · `slow_pull` · `pan_lr` · `pan_rl` · `beat_punch` · `micro_drift` · `ken_burns_4k` · `mask_reveal`
- Motion presets (`presets/motion_styles/`): `calm_luxury` · `editorial_doc` · `high_energy_reel` · `corporate_clean`
- 4K Parallax curves: `keynote_push` · `counter_drift` · `cinematic_rise`

## 6. Smart Voice & Music Auto-Balance (`ovs.py cinema-mix`)
```bash
python ovs.py cinema-mix --voice voice.wav --music track.mp3 --voice-preset broadcast_warm --duck-preset balanced --music-gap-db 18 --out master.wav
```
Measures real voice & music LUFS **before** mixing, holds your target dB speech-to-music gap (`-18 dB` default), swells `+6 dB` during pauses/end-cards, and saves `audio_balance.json`.

## 7. Client Style Gallery (`ovs.py preview-styles`)
```bash
python ovs.py preview-styles --video clip.mp4 --client acme_cafe --out STYLE_GALLERY.png
```
