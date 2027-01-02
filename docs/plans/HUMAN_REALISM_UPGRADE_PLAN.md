# Human-Realism Upgrade Plan (`v8.7`)

Goal: make Open Video Studio edits **look, sound, and feel genuinely human-cut** while staying **100% free-only, local-first, zero-UI, and commercial-safe**.

## What to Use vs. What NOT to Use

| Area | USE | DO NOT USE |
| --- | --- | --- |
| Cuts & Pacing | ~80% straight hard cuts, J/L-cuts, asymmetric beat lengths, `0.4–0.8s` reaction holds | Metronome equal-length beats, transition spam, top progress bars |
| Camera Motion | Locked tripod on proof/CTA beats, gentle eased push-ins, eye-line anchored punch-ins | Left→right→left ping-pong loops, linear `zoompan`, constant drift everywhere |
| Captions | One cohesive font family per video, meaning-driven keyword highlights, `behind_actor` depth words | Neon `#facc15` karaoke spam, highlighting long filler adverbs, font hopping |
| Audio | RNNoise wet/dry `0.65–0.75`, **source-extracted room tone** (`-41 dBFS`), softened breaths (`150–250ms`), round-robin SFX with pitch/gain drift | `100%` RNNoise (watery voice), dead digital silence gaps, identical repeated whooshes |
| Color & Texture | Dynamic LUT blend `0.45–0.65`, skin-safe CAS cap (`<= 0.14`), frame-sampled accent color | Heavy baked `100%` orange/teal LUTs, over-sharpened pores, default neon yellow |
| Dependencies | Free local tools (FFmpeg, HyperFrames, GSAP, `faster-whisper`, `rembg`, `librosa`, optional `mediapipe`, CC0 packs) | Paid APIs, watermarked free tiers, unverified auto-fetched stock from raw nouns |

## Implementation Phases

### Phase 1 — Real Audio & Easing Execution (Implemented)
- `src/audio/voice_polish.py`: added `extract_room_tone_window()`, `build_room_tone_loop_filter()`, and `select_sfx_variant()` round-robin pool selector.
- `src/graphics/motion_blocks.py`: stopped collapsing `cubic-bezier(...)` curves blindly down to `power3.out`; emits safe GSAP `CustomEase` helper call when available.

### Phase 2 — Complete Batch 1 Human-Editor Motion Blocks (Implemented)
- Added the 4 remaining blocks from `docs/HUMAN_EDITOR_PLAYBOOK.md` to `src/graphics/motion_blocks.py`:
  - `process_icon_row`
  - `fanned_card_deck`
  - `hex_node_diagram`
  - `triple_split`
  *(Existing: `rec_viewfinder`, `glass_alert_stack`, `strikethrough_slash`, `oval_highlight`, `pill_stack_cascade`.)*

### Phase 3 — Eye-Line & Blink Safety (Implemented)
- `src/qc/blink_eye_guard.py` (`python ovs.py blink-guard`): detects eye-line anchor ratio (`eye_y_ratio`) and flags unstable/blink-risk cut frames (graceful OpenCV fallback, zero hard crashes).

### Phase 4 — Caption Typo QA & Review Flow (Implemented)
- `src/qc/caption_typo_qa.py` (`python ovs.py caption-qa`): detects duplicate adjacent words, repeated stutter tokens, unbalanced quotes/parens, and stray punctuation before render.
- Next follow-up: wire `--review-clips` into `src/core/bespoke_director.py` / `produce.py` to export short 1080p clips around flagged cuts only.
