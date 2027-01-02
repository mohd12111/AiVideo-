---
name: cinema-understanding
description: Expert human video editor rules for shot-scale continuity, J/L audio cuts, cut-on-action pacing, and emotional peak-moment B-roll placement.
---

# Expert Human Cinema Understanding

Follow these editorial principles before cutting or storyboarding any video:

## 1. Shot-Scale Continuity (Never Cut Wide → Wide on Same Axis)
- `content_intel.py` classifies each clip into `extreme_closeup`, `closeup`, `medium`, `wide_talking`, `wide_or_broll`, or `screen_demo`.
- **Rule of Scale Change:** Adjacent A-roll cuts must differ by at least one scale step (e.g., `medium` → `closeup` via `1.12x–1.18x` punch-in), or bridge with a `full_cutaway` B-roll shot or `framed_card`.
- **Protect Top Badges:** If `protect_top_badge` is `true`, lock focus at `top_badge_locked` (`y=0.0`) so digital zoom never clips burned-in logos or headers.

## 2. J-Cuts & L-Cuts Over Naked Hard Cuts
- Default talking-head → B-roll transitions to **`j_cut_lead`** (incoming B-roll audio/SFX or new topic starts `0.25s–0.45s` before the visual cut) or **`l_cut_trail`** (speaker voice continues smoothly under cutaway proof).
- Reserve flashy transitions (`zoom_in`, `film_burn`, `circle_open`) strictly for **chapter pivots** or **hook-to-story** turns.

## 3. Peak-Emotion & Proof Anchoring
- Place **evidence / product B-roll** on concrete claims, numbers, or physical mechanisms — never generic filler clips.
- Hold high-information **final poster / CTA cards** cleanly for at least `1.5s–2.0s` without distracting top progress bars or counters.
