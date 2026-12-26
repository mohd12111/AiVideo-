#!/usr/bin/env python3
"""
Open Video Studio v7.1.0 — Shared Viral Creative Style Catalog.
Single source of truth for:
  - 14 Caption Styles (incl. Hormozi Pop, Beast Bold, Glass Pill, Neon Glow, Two-Tone Editorial, Reel Bounce)
  - 18 Optical Transitions (FFmpeg xfade + whip/wipe/circle/radial/pixel/flash)
  - 6 Camera Movement Styles (Auto Dynamic, Ken Burns Push, Handheld Doc, Punch Zoom, Calm Tripod, Drift)
  - 6 One-Click Viral Reel Blueprints
"""
from __future__ import annotations

from typing import Any

CAPTION_STYLES: list[dict[str, str]] = [
    {"id": "auto",               "label": "Auto (From Prompt / Brand)",  "group": "Smart Auto",      "badge": "AUTO"},
    {"id": "hormozi_pop",        "label": "Hormozi Pop (Bounce Yellow)", "group": "Viral Reels",     "badge": "HOT"},
    {"id": "beast_bold",         "label": "MrBeast Bold (Power Burst)",  "group": "Viral Reels",     "badge": "HOT"},
    {"id": "reel_bounce",        "label": "Reel Spring Bounce",          "group": "Viral Reels",     "badge": "NEW"},
    {"id": "karaoke_highlight",  "label": "Karaoke Word Highlight",      "group": "Viral Reels",     "badge": ""},
    {"id": "stacked_punch",      "label": "Stacked Vertical Punch",      "group": "Viral Reels",     "badge": ""},
    {"id": "bold_creator",       "label": "Bold Creator Shadow",         "group": "Viral Reels",     "badge": ""},
    {"id": "glass_pill",         "label": "Glass Pill Capsule (Apple)",  "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "editorial_frameless","label": "Editorial Frameless",         "group": "Clean & Modern",  "badge": ""},
    {"id": "two_tone_editorial", "label": "Two-Tone Magazine Serif",     "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "neon_glow",          "label": "Neon Glow Cyber",             "group": "Stylized & Doc",  "badge": "NEW"},
    {"id": "cinema_subtitle",    "label": "Cinema Documentary Serif",    "group": "Stylized & Doc",  "badge": ""},
    {"id": "typewriter_doc",     "label": "Typewriter Investigative",    "group": "Stylized & Doc",  "badge": ""},
    {"id": "minimal_mono",       "label": "Minimal Terminal Mono",       "group": "Stylized & Doc",  "badge": ""},
    {"id": "split_accent",       "label": "Split Weight Accent",         "group": "Stylized & Doc",  "badge": ""},
]

CAMERA_STYLES: list[dict[str, str]] = [
    {"id": "auto",           "label": "Auto (Agent Picks Per Scene)", "desc": "Balances push-ins, wide anchors & subtle motion"},
    {"id": "punch_zoom",     "label": "Viral Punch Zoom (100→112%)", "desc": "Snappy retention zooms on key hooks & beats"},
    {"id": "ken_burns_push", "label": "Slow Cinema Push-In",          "desc": "Smooth continuous documentary push"},
    {"id": "handheld_doc",   "label": "Organic Handheld Doc",         "desc": "Subtle breathing motion for authentic feel"},
    {"id": "orbit_drift",    "label": "Gentle Pan / Drift",           "desc": "Soft lateral drift for product & B-roll scenes"},
    {"id": "calm_tripod",    "label": "Locked Tripod (Ultra Clean)",  "desc": "Zero digital zoom — max pixel sharpness"},
]

TRANSITION_STYLES: list[dict[str, str]] = [
    {"id": "auto",        "label": "Auto Cinema Rhythm",          "xfade": ""},
    {"id": "whip_left",   "label": "Whip Pan Left",               "xfade": "smoothleft"},
    {"id": "whip_right",  "label": "Whip Pan Right",              "xfade": "smoothright"},
    {"id": "whip_up",     "label": "Whip Swipe Up",               "xfade": "smoothup"},
    {"id": "whip_down",   "label": "Whip Swipe Down",             "xfade": "smoothdown"},
    {"id": "zoom_in",     "label": "Zoom Punch",                  "xfade": "zoomin"},
    {"id": "dissolve",    "label": "Smooth Dissolve",             "xfade": "fade"},
    {"id": "luma_fade",   "label": "Dip to Black (Netflix)",      "xfade": "fadeblack"},
    {"id": "film_burn",   "label": "Flash / Film Burn",           "xfade": "fadewhite"},
    {"id": "slide_left",  "label": "Slide Push Left",             "xfade": "slideleft"},
    {"id": "slide_right", "label": "Slide Push Right",            "xfade": "slideright"},
    {"id": "circle_open", "label": "Circle Reveal (Iris)",        "xfade": "circleopen"},
    {"id": "radial_wipe", "label": "Radial Clock Wipe",           "xfade": "radial"},
    {"id": "diag_wipe",   "label": "Diagonal Sweep",              "xfade": "diagtl"},
    {"id": "squeeze_h",   "label": "Horizontal Squeeze",          "xfade": "squeezeh"},
    {"id": "pixelize",    "label": "Digital Glitch Pixelize",     "xfade": "pixelize"},
    {"id": "hl_wind",     "label": "Wind Streak Blur",            "xfade": "hlwind"},
    {"id": "hard_cut",    "label": "Crisp Hard Cut",              "xfade": ""},
]

REEL_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "id": "hormozi_reel",
        "name": "Hormozi Retention",
        "prompt": "High energy viral Instagram Reel style, Hormozi bounce yellow captions, punch zoom camera, whip pan transitions, bold hook, tight pacing, crisp clarity, balanced voice",
        "caption_style": "hormozi_pop",
        "camera_style": "punch_zoom",
        "transition_style": "whip_left",
    },
    {
        "id": "apple_glass",
        "name": "Apple Clean Glass",
        "prompt": "Clean modern Apple keynote showcase, glass pill captions, smooth slow push-in camera, gentle dissolve transitions, neutral true colors, crisp sharpness",
        "caption_style": "glass_pill",
        "camera_style": "ken_burns_push",
        "transition_style": "dissolve",
    },
    {
        "id": "netflix_doc",
        "name": "Netflix Documentary",
        "prompt": "Netflix documentary style, cinema serif captions, slow push-in camera, dip to black transitions, moody high contrast color grade, deep balanced voice",
        "caption_style": "cinema_subtitle",
        "camera_style": "ken_burns_push",
        "transition_style": "luma_fade",
    },
    {
        "id": "neon_tech",
        "name": "Tech Neon Fast-Cut",
        "prompt": "Fast futuristic tech reel, neon glow captions, digital glitch pixelize and zoom transitions, punch zoom camera, cool industrial color look",
        "caption_style": "neon_glow",
        "camera_style": "punch_zoom",
        "transition_style": "zoom_in",
    },
    {
        "id": "luxury_editorial",
        "name": "Luxury Two-Tone",
        "prompt": "Luxury editorial brand film, two-tone serif captions, golden warm product look, soft lateral drift camera, flash film burn transitions",
        "caption_style": "two_tone_editorial",
        "camera_style": "orbit_drift",
        "transition_style": "film_burn",
    },
    {
        "id": "beast_viral",
        "name": "MrBeast High-Energy",
        "prompt": "Maximum retention creator edit, MrBeast bold uppercase captions, rapid whip pan and zoom transitions, energetic pacing, punch zoom camera, vibrant commercial color",
        "caption_style": "beast_bold",
        "camera_style": "punch_zoom",
        "transition_style": "whip_right",
    },
]


def detect_caption_style_from_prompt(prompt: str, requested: str = "auto") -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in CAPTION_STYLES if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    rules = [
        (("hormozi", "alex hormozi", "yellow bounce", "bounce yellow"), "hormozi_pop"),
        (("mrbeast", "beast", "power burst"), "beast_bold"),
        (("reel bounce", "spring bounce", "bouncy"), "reel_bounce"),
        (("glass pill", "frosted pill", "apple caption", "capsule", "glass subtitle"), "glass_pill"),
        (("neon", "cyber", "glow caption", "glowing"), "neon_glow"),
        (("two-tone", "two tone", "magazine", "luxury serif"), "two_tone_editorial"),
        (("karaoke", "word highlight", "sing along"), "karaoke_highlight"),
        (("typewriter", "investigative", "true crime"), "typewriter_doc"),
        (("stacked", "vertical punch"), "stacked_punch"),
        (("mono", "terminal", "code style"), "minimal_mono"),
        (("bold creator", "creator bold"), "bold_creator"),
        (("cinema", "netflix", "documentary", "film subtitle", "serif"), "cinema_subtitle"),
        (("split accent", "split weight"), "split_accent"),
    ]
    for kws, sid in rules:
        if any(k in pl for k in kws):
            return sid
    if any(k in pl for k in ("reel", "short", "tiktok", "instagram", "viral", "high energy")):
        return "hormozi_pop"
    return "editorial_frameless"


def detect_camera_style_from_prompt(prompt: str, requested: str = "auto") -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in CAMERA_STYLES if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    if any(k in pl for k in ("punch zoom", "zoom punch", "snappy", "reel", "viral", "tiktok", "hormozi", "mrbeast", "high energy")):
        return "punch_zoom"
    if any(k in pl for k in ("handheld", "organic", "raw doc", "authentic")):
        return "handheld_doc"
    if any(k in pl for k in ("tripod", "locked", "static", "no zoom", "sharpest")):
        return "calm_tripod"
    if any(k in pl for k in ("orbit", "drift", "pan", "parallax", "luxury")):
        return "orbit_drift"
    return "ken_burns_push"


def get_public_presets() -> dict[str, Any]:
    return {
        "caption_styles": CAPTION_STYLES,
        "camera_styles": CAMERA_STYLES,
        "transition_styles": TRANSITION_STYLES,
        "blueprints": REEL_BLUEPRINTS,
    }
