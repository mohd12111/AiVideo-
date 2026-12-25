#!/usr/bin/env python3
"""
Built-In Free Prompt Director (zero AI tokens, 100% local).
Translates natural creative requests like:
  "Make this look like a Netflix documentary."
  "High-energy luxury product ad with dark moody vibes."
  "Warm emotional wedding highlight film."
into a complete 6-department director_plan.json controlling:
  1. Camera Movement  2. Color Grading  3. Music & Auto-Balance
  4. Pacing & Story Style  5. Titles & Captions  6. Sound Effects

Usage:
  python ovs.py direct "Make this look like a Netflix documentary." --out director_plan.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DIRECTOR_LOOKS: list[dict[str, Any]] = [
    {
        "id": "netflix_documentary",
        "keywords": ("netflix", "documentary", "doc", "journalism", "true crime", "deep dive", "storytelling"),
        "label": "Netflix Documentary",
        "edit_style": "documentary",
        "camera_movement": "slow_push",
        "color_grading": {"lut": "high_contrast_doc.cube", "halation": 0.08, "clarity": 0.14, "letterbox": False},
        "music": {"mood": "atmospheric_tension", "duck_preset": "subtle", "music_gap_db": 15, "target_lufs": -16},
        "pacing": {"shot_sec": "3.0-6.0s", "transition": "luma_fade", "transition_dur": 0.55},
        "titles_captions": {"caption_style": "cinema_subtitle", "opening_card": "minimal_serif", "chapter_pills": True},
        "sound_effects": {"density": "subtle_ambience", "room_tone": True, "whoosh_db": -24},
    },
    {
        "id": "apple_keynote_product",
        "keywords": ("apple", "keynote", "minimal", "clean", "sleek", "flagship", "launch", "tech", "saas"),
        "label": "Apple-Style Minimal Product",
        "edit_style": "corporate",
        "camera_movement": "slow_push",
        "color_grading": {"lut": "neutral_film_balance.cube", "halation": 0.0, "clarity": 0.18, "letterbox": False},
        "music": {"mood": "clean_modern", "duck_preset": "balanced", "music_gap_db": 18, "target_lufs": -14},
        "pacing": {"shot_sec": "2.0-3.5s", "transition": "dissolve", "transition_dur": 0.40},
        "titles_captions": {"caption_style": "split_accent", "opening_card": "parallax_depth", "chapter_pills": True},
        "sound_effects": {"density": "crisp_minimal", "room_tone": True, "whoosh_db": -23},
    },
    {
        "id": "luxury_commercial",
        "keywords": ("luxury", "premium", "watch", "perfume", "jewelry", "gold", "elegant", "high-end", "expensive"),
        "label": "Luxury Commercial",
        "edit_style": "commercial",
        "camera_movement": "slow_pull",
        "color_grading": {"lut": "golden_product.cube", "halation": 0.12, "clarity": 0.16, "letterbox": True},
        "music": {"mood": "cinematic_warm", "duck_preset": "subtle", "music_gap_db": 13, "target_lufs": -14},
        "pacing": {"shot_sec": "2.2-4.2s", "transition": "luma_fade", "transition_dur": 0.65},
        "titles_captions": {"caption_style": "cinema_subtitle", "opening_card": "serif_fade", "chapter_pills": False},
        "sound_effects": {"density": "refined_riser", "room_tone": True, "whoosh_db": -24},
    },
    {
        "id": "high_energy_ad",
        "keywords": ("ad", "reel", "shorts", "tiktok", "viral", "fast", "high-energy", "energetic", "sale", "offer", "converting"),
        "label": "High-Energy Converting Ad / Reel",
        "edit_style": "product_ad",
        "camera_movement": "beat_punch",
        "color_grading": {"lut": "warm_commercial.cube", "halation": 0.0, "clarity": 0.16, "letterbox": False},
        "music": {"mood": "upbeat_drive", "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
        "pacing": {"shot_sec": "0.8-2.0s", "transition": "whip_left", "transition_dur": 0.25},
        "titles_captions": {"caption_style": "bold_creator", "opening_card": "hook_burst", "chapter_pills": False},
        "sound_effects": {"density": "punchy_whoosh", "room_tone": False, "whoosh_db": -20},
    },
    {
        "id": "wedding_film",
        "keywords": ("wedding", "emotional", "romantic", "love", "warm", "vintage", "film", "memories", "kodak"),
        "label": "Warm Cinematic Wedding Film",
        "edit_style": "wedding",
        "camera_movement": "slow_pull",
        "color_grading": {"lut": "kodak_warm_print.cube", "halation": 0.18, "clarity": 0.08, "letterbox": True},
        "music": {"mood": "acoustic_emotional", "duck_preset": "subtle", "music_gap_db": 12, "target_lufs": -16},
        "pacing": {"shot_sec": "3.5-7.0s", "transition": "film_burn", "transition_dur": 0.65},
        "titles_captions": {"caption_style": "cinema_subtitle", "opening_card": "classic_serif", "chapter_pills": False},
        "sound_effects": {"density": "organic_ambient", "room_tone": True, "whoosh_db": -26},
    },
    {
        "id": "hollywood_trailer",
        "keywords": ("hollywood", "trailer", "movie", "epic", "action", "blockbuster", "dramatic", "cinema", "teal"),
        "label": "Hollywood Cinema Trailer",
        "edit_style": "event_recap",
        "camera_movement": "zoom_in",
        "color_grading": {"lut": "teal_orange_cinema.cube", "halation": 0.14, "clarity": 0.18, "letterbox": True},
        "music": {"mood": "epic_trailer", "duck_preset": "balanced", "music_gap_db": 14, "target_lufs": -16},
        "pacing": {"shot_sec": "0.9-2.4s", "transition": "zoom_in", "transition_dur": 0.35},
        "titles_captions": {"caption_style": "stacked_punch", "opening_card": "wide_tracked_caps", "chapter_pills": True},
        "sound_effects": {"density": "cinematic_hits", "room_tone": True, "whoosh_db": -19},
    },
    {
        "id": "real_estate_tour",
        "keywords": ("real estate", "property", "house", "villa", "interior", "tour", "architecture", "hotel"),
        "label": "Real Estate Architectural Tour",
        "edit_style": "real_estate",
        "camera_movement": "pan_lr",
        "color_grading": {"lut": "golden_product.cube", "halation": 0.04, "clarity": 0.16, "letterbox": False},
        "music": {"mood": "smooth_lounge", "duck_preset": "subtle", "music_gap_db": 16, "target_lufs": -14},
        "pacing": {"shot_sec": "2.5-4.5s", "transition": "dissolve", "transition_dur": 0.50},
        "titles_captions": {"caption_style": "minimal_mono", "opening_card": "location_lower_third", "chapter_pills": True},
        "sound_effects": {"density": "subtle_ambience", "room_tone": True, "whoosh_db": -26},
    },
    {
        "id": "industrial_engineering",
        "keywords": ("industrial", "factory", "machine", "engineering", "bearing", "auto", "car", "hardware", "b2b"),
        "label": "Industrial / Engineering Showcase",
        "edit_style": "tutorial_explainer",
        "camera_movement": "micro_drift",
        "color_grading": {"lut": "cool_industrial.cube", "halation": 0.0, "clarity": 0.20, "letterbox": False},
        "music": {"mood": "focused_pulse", "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
        "pacing": {"shot_sec": "1.8-3.6s", "transition": "whip_right", "transition_dur": 0.30},
        "titles_captions": {"caption_style": "editorial_frameless", "opening_card": "spec_strip", "chapter_pills": True},
        "sound_effects": {"density": "mechanical_clean", "room_tone": True, "whoosh_db": -22},
    },
    {
        "id": "creator_vlog",
        "keywords": ("vlog", "youtube", "casual", "founder", "daily", "podcast", "talking", "natural"),
        "label": "Modern Creator Vlog / Explainer",
        "edit_style": "vlog",
        "camera_movement": "micro_drift",
        "color_grading": {"lut": "neutral_film_balance.cube", "halation": 0.0, "clarity": 0.14, "letterbox": False},
        "music": {"mood": "warm_lofi", "duck_preset": "balanced", "music_gap_db": 18, "target_lufs": -14},
        "pacing": {"shot_sec": "1.8-3.8s", "transition": "dissolve", "transition_dur": 0.32},
        "titles_captions": {"caption_style": "editorial_frameless", "opening_card": "clean_lower_third", "chapter_pills": False},
        "sound_effects": {"density": "light_clean", "room_tone": True, "whoosh_db": -24},
    },
]


def direct_prompt(prompt: str, out_json: Path | None = None) -> dict[str, Any]:
    txt = prompt.lower().strip()
    best_look = DIRECTOR_LOOKS[-1]
    best_hits = 0
    matched_kw: list[str] = []
    for look in DIRECTOR_LOOKS:
        hits = [kw for kw in look["keywords"] if re.search(rf"\b{re.escape(kw)}\b", txt)]
        if len(hits) > best_hits:
            best_hits = len(hits)
            best_look = look
            matched_kw = hits

    # Fine-grained mood modifiers layered on top of matched look
    plan = json.loads(json.dumps(best_look))
    plan["prompt"] = prompt
    plan["matched_keywords"] = matched_kw
    plan["confidence_pct"] = min(98, 60 + 12 * best_hits) if best_hits else 55
    if any(w in txt for w in ("dark", "moody", "noir")):
        plan["color_grading"]["lut"] = "bleach_bypass.cube"
    if any(w in txt for w in ("bright", "warm", "sunny")):
        plan["color_grading"]["lut"] = "warm_commercial.cube"
    if any(w in txt for w in ("slow", "calm", "chill", "relaxed")):
        plan["pacing"]["transition"] = "dissolve"
        plan["pacing"]["transition_dur"] = 0.60
    if any(w in txt for w in ("fast", "punchy", "hype", "quick")):
        plan["pacing"]["transition"] = "whip_left"
        plan["pacing"]["transition_dur"] = 0.24
    if any(w in txt for w in ("no music", "voice only")):
        plan["music"]["duck_preset"] = "off"
    if any(w in txt for w in ("karaoke",)):
        plan["titles_captions"]["caption_style"] = "karaoke_highlight"
    if any(w in txt for w in ("mono", "technical")):
        plan["titles_captions"]["caption_style"] = "minimal_mono"

    plan["recommended_cli"] = (
        f"python ovs.py edit <project> --client <slug> "
        f"--caption-style {plan['titles_captions']['caption_style']} "
        f"--duck-preset {plan['music']['duck_preset']} "
        f"--music-gap-db {plan['music']['music_gap_db']} "
        f"--clarity {plan['color_grading']['clarity']}"
    )
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(f"DIRECTOR_OK: look={plan['label']} ({plan['confidence_pct']}%) | lut={plan['color_grading']['lut']} | cap={plan['titles_captions']['caption_style']} | tx={plan['pacing']['transition']} | gap=-{plan['music']['music_gap_db']}dB")
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Built-in free Prompt Director (zero AI tokens).")
    ap.add_argument("prompt", help="Creative direction, e.g. 'Make this look like a Netflix documentary.'")
    ap.add_argument("--out", default="", help="Optional director_plan.json output path")
    args = ap.parse_args()
    direct_prompt(args.prompt, Path(args.out) if args.out else None)


if __name__ == "__main__":
    main()
