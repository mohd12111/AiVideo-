#!/usr/bin/env python3
"""
Open Video Studio v8.2.0 — Shared Viral Creative Style Catalog.
Single source of truth for:
  - 15 Caption Styles (+ auto, incl. Hormozi Pop, Beast Bold, Glass Pill, Neon Glow, Two-Tone Editorial, Reel Bounce)
  - 6 Caption Types (word_pop, line_subtitle, karaoke_sweep, phrase_block, kinetic_stack, dual_highlight)
  - 12 Spatial Caption Placements (+ auto)
  - 7 Camera Movement Styles (+ auto) & 6 Focus Modes
  - 18 Optical Transitions (+ auto) & 7 Animation Presets
  - 5 B-Roll Layout Modes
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
    {"id": "word_pop_scale",     "label": "Dynamic Word-Pop Scale",      "group": "Viral Reels",     "badge": "NEW"},
    {"id": "hook_split_dual",    "label": "Hook Split Two-Color",        "group": "Viral Reels",     "badge": "NEW"},
    {"id": "glass_pill",         "label": "Glass Pill Capsule (Apple)",  "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "editorial_frameless","label": "Editorial Frameless",         "group": "Clean & Modern",  "badge": ""},
    {"id": "two_tone_editorial", "label": "Two-Tone Magazine Serif",     "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "glass_float_card",   "label": "Glassmorphic Floating Card",  "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "editorial_pullquote","label": "Editorial Pull-Quote Serif",  "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "minimal_whisper",    "label": "Minimal Whisper Subtitle",    "group": "Clean & Modern",  "badge": "NEW"},
    {"id": "bilingual_dual",     "label": "Bilingual / Hinglish Stack",  "group": "Clean & Modern",  "badge": "HOT"},
    {"id": "outline_ghost",      "label": "Hollow Ghost Outline",        "group": "Stylized & Doc",  "badge": "NEW"},
    {"id": "neon_glow",          "label": "Neon Glow Cyber",             "group": "Stylized & Doc",  "badge": "NEW"},
    {"id": "cinema_subtitle",    "label": "Cinema Documentary Serif",    "group": "Stylized & Doc",  "badge": ""},
    {"id": "doc_lower_third",    "label": "Documentary Lower-Third",     "group": "Stylized & Doc",  "badge": "NEW"},
    {"id": "typewriter_doc",     "label": "Typewriter Investigative",    "group": "Stylized & Doc",  "badge": ""},
    {"id": "minimal_mono",       "label": "Minimal Terminal Mono",       "group": "Stylized & Doc",  "badge": ""},
    {"id": "code_terminal",      "label": "Code / Terminal Highlight",   "group": "Stylized & Doc",  "badge": "NEW"},
    {"id": "split_accent",       "label": "Split Weight Accent",         "group": "Stylized & Doc",  "badge": ""},
    {"id": "behind_depth",       "label": "Behind-Subject 3D Depth",     "group": "Depth & Studio",  "badge": "HOT"},
    {"id": "podcast_wave",       "label": "Podcast Wave-Bar Caption",    "group": "Depth & Studio",  "badge": "NEW"},
    {"id": "handwritten_accent", "label": "Kinetic Handwritten Accent",  "group": "Depth & Studio",  "badge": "NEW"},
    {"id": "news_ticker",        "label": "Broadcast News Ticker",       "group": "Depth & Studio",  "badge": "NEW"},
]

CAMERA_STYLES: list[dict[str, str]] = [
    {"id": "auto",               "label": "Auto (Agent Picks Per Scene)", "desc": "Balances push-ins, wide anchors & subtle motion"},
    {"id": "snap_hook_zoom",     "label": "Snap Hook Zoom (100→114→104)","desc": "Fast attention-grabbing opening zoom easing back"},
    {"id": "punch_zoom",         "label": "Viral Punch Zoom (100→112%)", "desc": "Snappy retention zooms on key hooks & beats"},
    {"id": "snap_beat_zoom",     "label": "Audio-Beat Snap Zoom",        "desc": "Micro scale hit synced precisely to transient/downbeat"},
    {"id": "ken_burns_push",     "label": "Slow Cinema Push-In",          "desc": "Smooth eased documentary push toward eye line"},
    {"id": "handheld_doc",       "label": "Organic Handheld Doc",         "desc": "Dual-wave subtle breathing motion (sharpness locked)"},
    {"id": "handheld_perlin",    "label": "Perlin Organic Micro-Drift",   "desc": "Non-repeating camera-operator drift (zero robotic sine)"},
    {"id": "orbit_drift",        "label": "Gentle Pan / Drift",           "desc": "Smooth eased lateral glide for product & B-roll"},
    {"id": "whip_pan_entry",     "label": "Whip-Pan Directional Entry",   "desc": "Fast horizontal whip settle with subtle motion blur"},
    {"id": "dolly_zoom_vertigo", "label": "Vertigo / Dolly-Zoom Tension", "desc": "Background-expanding push for dramatic hook reveals"},
    {"id": "tilt_card_pan",      "label": "3D Tilt-Card Perspective Pan", "desc": "Subtle 3D perspective glide for UI, docs & flyers"},
    {"id": "ots_peek",           "label": "Over-the-Shoulder Peek",       "desc": "Asymmetric foreground framing revealing subject/screen"},
    {"id": "crane_rise",         "label": "Architectural Crane Rise",     "desc": "Slow vertical upward reveal for buildings & hero shots"},
    {"id": "focus_follow_pan",   "label": "Focus-Follow Subject Track",   "desc": "Smooth YuNet/POI tracking keeping speaker eyes locked"},
    {"id": "tabletop_glide",     "label": "Tabletop Overhead Glide",      "desc": "Smooth top-down lateral pass for unboxing & flat-lays"},
    {"id": "calm_tripod",        "label": "Locked Tripod (Ultra Clean)",  "desc": "Zero digital zoom — maximum native pixel sharpness"},
]

CAPTION_PLACEMENTS: list[dict[str, str]] = [
    {"id": "auto",             "label": "Auto (Smart Safe Zone)",       "group": "Smart & Face-Aware", "badge": "AUTO", "desc": "Picks best clear zone away from face & app UI"},
    {"id": "safe_bottom",      "label": "Standard Safe Bottom",         "group": "Smart & Face-Aware", "badge": "",     "desc": "Clean classic Reel/YouTube lower safe area"},
    {"id": "chin_track",       "label": "Follow Chin (Face-Aware)",     "group": "Smart & Face-Aware", "badge": "NEW",  "desc": "YuNet locks caption right below speaker's chin"},
    {"id": "above_head",       "label": "Above Actor Head",             "group": "Smart & Face-Aware", "badge": "HOT",  "desc": "Floats cleanly above the speaker's headroom"},
    {"id": "eyeline_safe",     "label": "Eye-Line Balanced Lower",      "group": "Smart & Face-Aware", "badge": "NEW",  "desc": "Sits comfortably below chest line without hiding hands"},
    {"id": "behind_actor",     "label": "Behind the Actor (3D Depth)",  "group": "Viral 3D & Curved",  "badge": "HOT",  "desc": "Giant text layered behind speaker via depth/rembg mask"},
    {"id": "curved_arc",       "label": "Curved Arc (Over Head)",       "group": "Viral 3D & Curved",  "badge": "NEW",  "desc": "Smooth rainbow arc text bending above speaker"},
    {"id": "curved_under",     "label": "Curved Smile (Under Chin)",    "group": "Viral 3D & Curved",  "badge": "NEW",  "desc": "Upward cradle arc hugging below chin or product"},
    {"id": "diagonal_tilt",    "label": "Diagonal Tilt (-8°)",          "group": "Viral 3D & Curved",  "badge": "NEW",  "desc": "Energetic slanted creator typography"},
    {"id": "depth_shoulder",   "label": "Behind-Shoulder Parallax",     "group": "Viral 3D & Curved",  "badge": "NEW",  "desc": "Tucks keyword behind speaker shoulder via depth mask"},
    {"id": "side_callout",     "label": "Side Callout (Auto Empty)",    "group": "Split & Layout",     "badge": "NEW",  "desc": "Automatically uses open left/right space by face"},
    {"id": "left_stack",       "label": "Left Vertical Column",         "group": "Split & Layout",     "badge": "",     "desc": "Stacked bold captions pinned on left third"},
    {"id": "right_stack",      "label": "Right Vertical Column",        "group": "Split & Layout",     "badge": "",     "desc": "Stacked bold captions pinned on right third"},
    {"id": "hook_to_bottom",   "label": "Center Hook → Bottom Body",    "group": "Split & Layout",     "badge": "HOT",  "desc": "Big center punch hook (0–3s), then safe bottom"},
    {"id": "top_banner",       "label": "Top Floating Header",          "group": "Split & Layout",     "badge": "",     "desc": "Clean headline pinned in upper third"},
    {"id": "split_bottom_bar", "label": "Split-Screen Center Seam",     "group": "Split & Layout",     "badge": "NEW",  "desc": "Anchors captions cleanly on 50/50 split divider"},
    {"id": "lower_third_left", "label": "Broadcast Lower-Third Left",   "group": "Split & Layout",     "badge": "NEW",  "desc": "Classic documentary name/topic bar on lower-left"},
    {"id": "cinema_letterbox", "label": "Cinema Matte Bottom Band",     "group": "Split & Layout",     "badge": "NEW",  "desc": "Rests inside subtle 2.39:1 bottom matte margin"},
]

TRANSITION_STYLES: list[dict[str, str]] = [
    {"id": "auto",           "label": "Auto Cinema Rhythm",          "xfade": ""},
    {"id": "hard_cut",       "label": "Crisp Hard Cut",              "xfade": ""},
    {"id": "j_cut_lead",     "label": "J-Cut (Audio Leads Picture)", "xfade": ""},
    {"id": "l_cut_trail",    "label": "L-Cut (Audio Trails Picture)","xfade": ""},
    {"id": "whip_left",      "label": "Whip Pan Left",               "xfade": "smoothleft"},
    {"id": "whip_right",     "label": "Whip Pan Right",              "xfade": "smoothright"},
    {"id": "whip_up",        "label": "Whip Swipe Up",               "xfade": "smoothup"},
    {"id": "whip_down",      "label": "Whip Swipe Down",             "xfade": "smoothdown"},
    {"id": "zoom_in",        "label": "Zoom Punch",                  "xfade": "zoomin"},
    {"id": "dissolve",       "label": "Smooth Dissolve",             "xfade": "fade"},
    {"id": "luma_fade",      "label": "Dip to Black (Netflix)",      "xfade": "fadeblack"},
    {"id": "film_burn",      "label": "Flash / Film Burn",           "xfade": "fadewhite"},
    {"id": "fade_grays",     "label": "Desaturate Fade",             "xfade": "fadegrays"},
    {"id": "slide_left",     "label": "Slide Push Left",             "xfade": "slideleft"},
    {"id": "slide_right",    "label": "Slide Push Right",            "xfade": "slideright"},
    {"id": "slide_up",       "label": "Slide Push Up",               "xfade": "slideup"},
    {"id": "slide_down",     "label": "Slide Push Down",             "xfade": "slidedown"},
    {"id": "wipe_left",      "label": "Hard Wipe Left",              "xfade": "wipeleft"},
    {"id": "wipe_right",     "label": "Hard Wipe Right",             "xfade": "wiperight"},
    {"id": "wipe_up",        "label": "Hard Wipe Up",                "xfade": "wipeup"},
    {"id": "wipe_down",      "label": "Hard Wipe Down",              "xfade": "wipedown"},
    {"id": "cover_left",     "label": "Card Cover Left",             "xfade": "coverleft"},
    {"id": "cover_right",    "label": "Card Cover Right",            "xfade": "coverright"},
    {"id": "reveal_left",    "label": "Card Reveal Left",            "xfade": "revealleft"},
    {"id": "reveal_right",   "label": "Card Reveal Right",           "xfade": "revealright"},
    {"id": "circle_open",    "label": "Circle Reveal (Iris)",        "xfade": "circleopen"},
    {"id": "circle_close",   "label": "Circle Close (Iris)",         "xfade": "circleclose"},
    {"id": "circle_crop",    "label": "Circle Crop Snap",            "xfade": "circlecrop"},
    {"id": "radial_wipe",    "label": "Radial Clock Wipe",           "xfade": "radial"},
    {"id": "diag_wipe",      "label": "Diagonal Sweep TL",           "xfade": "diagtl"},
    {"id": "diag_tr",        "label": "Diagonal Sweep TR",           "xfade": "diagtr"},
    {"id": "squeeze_h",      "label": "Horizontal Squeeze",          "xfade": "squeezeh"},
    {"id": "squeeze_v",      "label": "Vertical Squeeze",            "xfade": "squeezev"},
    {"id": "pixelize",       "label": "Digital Glitch Pixelize",     "xfade": "pixelize"},
    {"id": "hl_wind",        "label": "Wind Streak Blur",            "xfade": "hlwind"},
    {"id": "hr_wind",        "label": "Wind Streak Blur Right",      "xfade": "hrwind"},
]

CAPTION_TYPES: list[dict[str, str]] = [
    {"id": "auto",            "label": "Auto (From Video Tone)",        "desc": "Matches caption cadence to speaking pace & style"},
    {"id": "word_pop",        "label": "Word-by-Word Pop (1-3 words)",  "desc": "High-retention short bursts with active keyword pop"},
    {"id": "karaoke_sweep",   "label": "Karaoke Active Sweep",          "desc": "Phrase stays visible while active word highlights"},
    {"id": "phrase_block",    "label": "Editorial Phrase (4-6 words)",  "desc": "Clean balanced line chunks for explainers & docs"},
    {"id": "line_subtitle",   "label": "Classic Subtitle Line",         "desc": "Full readable sentence line (cinema / accessibility)"},
    {"id": "kinetic_stack",   "label": "Kinetic Stacked Burst",         "desc": "Multi-line vertical word build for hooks & stats"},
    {"id": "dual_highlight",  "label": "Dual-Color Keyword Emphasis",   "desc": "Neutral base text with accent-colored power words"},
    {"id": "bilingual_pair",  "label": "Bilingual Dual-Line Pair",      "desc": "Primary Hinglish/regional line + English translation"},
    {"id": "speaker_tag",     "label": "Speaker Name + Role Tag",       "desc": "Lower-third speaker identification on first appearance"},
    {"id": "chapter_callout", "label": "Beat / Chapter Pill",           "desc": "Compact topic badge marking structural transitions"},
    {"id": "stat_callout",    "label": "Verified Number Callout",       "desc": "Bold figure + unit lockup strictly from brief/script"},
    {"id": "whisper_caption", "label": "Restrained Cinema Caption",     "desc": "Low-profile small-caps subtitle for calm storytelling"},
]

FOCUS_MODES: list[dict[str, str]] = [
    {"id": "auto",                 "label": "Auto (Face / Depth Aware)",   "desc": "Locks eyes via YuNet, protects burned-in top badges"},
    {"id": "face_eyes",            "label": "Lock Speaker Eyes (YuNet)",   "desc": "Zoom & pan centered cleanly on speaker eye line"},
    {"id": "top_badge_locked",     "label": "Protect Top Logo / Badge",    "desc": "Anchors zoom at y=0% so top header NEVER crops"},
    {"id": "product_center",       "label": "Product / Center Hero",       "desc": "Centered focal framing for demos & unboxings"},
    {"id": "rule_of_thirds_left",  "label": "Rule of Thirds (Left)",       "desc": "Frames subject left to open right-side callout lane"},
    {"id": "rule_of_thirds_right", "label": "Rule of Thirds (Right)",      "desc": "Frames subject right to open left-side callout lane"},
    {"id": "wide_full_frame",      "label": "Full Frame (Zero Reframe)",   "desc": "Native framing preserved with zero focal crop"},
    {"id": "subject_bokeh",        "label": "Subject Bokeh (Depth Blur)",  "desc": "Separates foreground speaker/product with soft BG blur"},
    {"id": "rack_focus_in",        "label": "Rack Focus (BG → Subject)",   "desc": "Smooth optical focus pull landing sharply on subject"},
    {"id": "rack_focus_out",       "label": "Rack Focus (Subject → BG)",   "desc": "Pulls focus to background reveal / context shot"},
    {"id": "tilt_shift_mini",      "label": "Tilt-Shift Selective Plane",  "desc": "Crisp horizontal focal band with soft top/bottom falloff"},
    {"id": "eye_sharp_pop",        "label": "Eye & Face Micro-Clarity",    "desc": "Subtle localized contrast/sharpness lift on face region"},
]

ANIMATION_PRESETS: list[dict[str, str]] = [
    {"id": "auto",             "label": "Auto (Match Beat Role)",     "ease": "power2.out",     "desc": "Chooses motion energy per beat (hook/proof/CTA)"},
    {"id": "spring_pop",       "label": "Spring Pop (Energetic)",     "ease": "back.out(2.0)",  "desc": "Snappy overshoot bounce for reels & hooks"},
    {"id": "smooth_editorial", "label": "Smooth Editorial Glide",     "ease": "power3.out",     "desc": "Refined decelerated rise for luxury & docs"},
    {"id": "slide_snap",       "label": "Directional Slide Snap",     "ease": "expo.out",       "desc": "Fast crisp slide-in for tech & B2B specs"},
    {"id": "kinetic_sweep",    "label": "Kinetic Mask Sweep",         "ease": "power2.inOut",   "desc": "Clean clip/wipe reveal synced to spoken beats"},
    {"id": "type_reveal",      "label": "Type / Stagger Reveal",      "ease": "power1.out",     "desc": "Sequential word/line reveal for storytelling"},
    {"id": "scale_punch",      "label": "Scale Punch Impact",         "ease": "back.out(1.5)",  "desc": "Bold scale hit for numbers, stats & offers"},
    {"id": "minimal_fade",     "label": "Minimal Subtle Fade",        "ease": "sine.inOut",     "desc": "Calm understated opacity blend"},
    {"id": "stamp_shockwave",  "label": "Rubber-Stamp + Shockwave",   "ease": "back.out(1.7)",  "desc": "Seal slam with expanding concentric ring ripple"},
    {"id": "magnifier_sweep",  "label": "Magnifier Evidence Sweep",   "ease": "sine.inOut",     "desc": "Smooth vector lens scanning below key proof line"},
    {"id": "kinetic_icon",     "label": "Shield / Gavel Kinetic Icon","ease": "power2.out",     "desc": "Animated SVG stroke-draw & micro-tap badge"},
    {"id": "card_flip_3d",     "label": "3D Perspective Card Flip",   "ease": "power3.out",     "desc": "Perspective rotateY entrance for proof/land cards"},
    {"id": "blueprint_draw",   "label": "SVG Blueprint Line-Draw",    "ease": "power2.out",     "desc": "Sequential stroke-dashoffset schematic reveal"},
    {"id": "before_after_wipe","label": "Before / After Split Wipe",  "ease": "power2.inOut",   "desc": "Vertical comparison divider revealing upgrade"},
    {"id": "radar_pulse",      "label": "Location Pin Radar Pulse",   "ease": "power1.out",     "desc": "Bouncing map pin with expanding ground ring"},
    {"id": "sheen_sweep",      "label": "Metallic Diagonal Sheen",    "ease": "power2.inOut",   "desc": "Single restrained light sweep across hero badge/card"},
]

LIGHTING_PRESETS: list[dict[str, str]] = [
    {"id": "auto",               "label": "Auto (From Exposure/Mood)", "desc": "Fixes backlit/flat/cool/warm issues automatically"},
    {"id": "studio_key_lift",    "label": "Soft Studio Key Lift",      "desc": "Gently lifts midtones & shadows for clean skin"},
    {"id": "golden_rim",         "label": "Golden Hour Rim Warmth",    "desc": "Warm amber highlight roll-off + rich contrast"},
    {"id": "moody_chiaroscuro",  "label": "Moody Chiaroscuro",         "desc": "Deep blacks, sculpted midtones & edge vignette"},
    {"id": "daylight_commercial","label": "Clean Daylight Commercial", "desc": "Crisp neutral whites & lively commercial pop"},
    {"id": "backlit_recovery",   "label": "Backlit Face Recovery",     "desc": "Recovers dark foreground subjects against bright BG"},
    {"id": "night_neon",         "label": "Night Neon Contrast",       "desc": "Clean shadow floor with vibrant cyan/magenta highlights"},
    {"id": "soft_halation",      "label": "Soft Film Halation Glow",   "desc": "Gentle highlight bloom for organic cinema feel"},
    {"id": "crisp_tech_desk",    "label": "Crisp Tech Desk",           "desc": "Cool-neutral clarity for UI, gadgets & workspaces"},
    {"id": "doc_matte",          "label": "Documentary Matte",         "desc": "Lifted blacks & natural restrained saturation"},
    {"id": "high_key_beauty",    "label": "High-Key Bright Studio",    "desc": "Airy bright exposure with gentle highlight roll-off"},
    {"id": "warm_tungsten",      "label": "Warm Tungsten Interior",    "desc": "Cozy indoor amber balance without muddy skin"},
    {"id": "cool_steel",         "label": "Cool Industrial Steel",     "desc": "Crisp desaturated blues & metallic midtone bite"},
]

BROLL_LAYOUTS: list[dict[str, str]] = [
    {"id": "auto",         "label": "Auto (Best Per Beat)",       "desc": "Picks cutaway, framed card or split based on face & asset"},
    {"id": "full_cutaway", "label": "Full-Screen Cutaway",        "desc": "Replaces frame briefly while voice continues seamlessly"},
    {"id": "framed_card",  "label": "Floating Framed Card",       "desc": "Crisp rounded card beside/below speaker without hiding face"},
    {"id": "split_screen", "label": "Split Screen (50/50)",       "desc": "Speaker + B-roll/product visual side by side or stacked"},
    {"id": "pip_card",     "label": "Corner Picture-in-Picture",  "desc": "Compact corner overlay keeping speaker dominant"},
    {"id": "none",         "label": "No B-Roll (A-Roll Only)",    "desc": "Pure speaker + motion graphics & captions only"},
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
    {
        "id": "authority_depth_reel",
        "name": "Authority Depth Reel",
        "prompt": "Authority talking-head reel, contrarian hook, behind speaker depth keywords, cohesive split weight accent captions, tactile slide and hard cut transitions, moody balanced color",
        "caption_style": "split_accent",
        "camera_style": "punch_zoom",
        "transition_style": "slide_left",
    },
    {
        "id": "kinetic_light_explainer",
        "name": "Kinetic Light Explainer",
        "prompt": "Minimal white background kinetic typography explainer, two-tone magazine serif and clean sans pairing, single accent color, smooth editorial glide, diagram motion blocks",
        "caption_style": "two_tone_editorial",
        "camera_style": "calm_tripod",
        "transition_style": "dissolve",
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
        (("two-tone", "two tone", "magazine", "luxury serif", "kinetic explainer", "white background", "minimal explainer"), "two_tone_editorial"),
        (("karaoke", "word highlight", "sing along"), "karaoke_highlight"),
        (("typewriter", "investigative", "true crime"), "typewriter_doc"),
        (("stacked", "vertical punch"), "stacked_punch"),
        (("outline", "ghost", "hollow"), "outline_ghost"),
        (("mono", "terminal", "code style"), "minimal_mono"),
        (("bold creator", "creator bold"), "bold_creator"),
        (("cinema", "netflix", "documentary", "film subtitle", "serif"), "cinema_subtitle"),
        (("split accent", "split weight", "authority", "manifesto", "behind speaker", "depth reel"), "split_accent"),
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
    if any(k in pl for k in ("snap hook", "hook zoom", "snap zoom")):
        return "snap_hook_zoom"
    return "ken_burns_push"


def detect_placement_from_prompt(prompt: str, requested: str = "auto") -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in CAPTION_PLACEMENTS if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    rules = [
        (("behind actor", "behind speaker", "behind head", "behind person", "3d depth", "text behind"), "behind_actor"),
        (("curved under", "smile arc", "under curve"), "curved_under"),
        (("curve", "curved", "arc text", "rainbow text"), "curved_arc"),
        (("above head", "over head", "on head", "top of head", "actor head"), "above_head"),
        (("follow chin", "under chin", "chin track"), "chin_track"),
        (("diagonal", "tilt", "slant"), "diagonal_tilt"),
        (("left side", "left column", "left stack"), "left_stack"),
        (("right side", "right column", "right stack"), "right_stack"),
        (("side callout", "beside actor", "next to speaker"), "side_callout"),
        (("center hook", "hook to bottom"), "hook_to_bottom"),
        (("top banner", "top header", "upper third"), "top_banner"),
    ]
    for kws, pid in rules:
        if any(k in pl for k in kws):
            return pid
    return "safe_bottom"


def build_dynamic_auto_mix(
    scenes_info: list[dict[str, Any]],
    prompt: str = "",
    *,
    requested_cap: str = "auto",
    requested_place: str = "auto",
    requested_cam: str = "auto",
    requested_tx: str = "auto",
) -> list[dict[str, str]]:
    """
    True Agentic Auto Director: assigns a tailored per-scene combination of
    caption_style, caption_placement, camera_style & transition_in matching each
    scene's narrative role & spoken content (Hook, Stat/Number, Question, Product,
    Explanation, Closing/CTA) — while respecting any explicit user selection!
    """
    pl = (prompt or "").lower()
    is_reel = any(k in pl for k in ("reel", "short", "tiktok", "instagram", "viral", "fast", "hormozi", "beast"))
    is_doc = any(k in pl for k in ("documentary", "netflix", "calm", "story", "cinema"))
    is_lux = any(k in pl for k in ("luxury", "premium", "gold", "editorial"))
    is_tech = any(k in pl for k in ("industrial", "engineering", "tech", "apple", "saas", "software", "keynote", "product", "b2b", "explainer"))
    # Real human-editor rule: keep ONE cohesive caption style that suits the video!
    # Only mix multiple different caption styles if explicitly requested.
    want_multi_caps = (requested_cap == "multi_mix") or any(
        k in pl for k in ("multi caption", "multiple caption", "different caption", "mix caption", "varied caption")
    )

    fixed_cap = "" if requested_cap in ("", "auto", "multi_mix") else requested_cap
    fixed_place = "" if requested_place in ("", "auto") else requested_place
    fixed_cam = "" if requested_cam in ("", "auto") else requested_cam
    fixed_tx = "" if requested_tx in ("", "auto", "auto_cinema") else requested_tx

    # Pick the single BEST signature caption style matching THIS video's tone & brand
    if fixed_cap:
        suited_cap = fixed_cap
    elif any(k in pl for k in ("hormozi", "mrbeast", "beast")):
        suited_cap = "hormozi_pop" if "hormozi" in pl else "beast_bold"
    elif is_lux:
        suited_cap = "two_tone_editorial"
    elif is_doc:
        suited_cap = "cinema_subtitle"
    elif is_tech:
        suited_cap = "glass_pill"
    elif is_reel:
        suited_cap = "bold_creator"
    else:
        suited_cap = "glass_pill"

    total = max(1, len(scenes_info))
    tx_pool_reel = ["whip_left", "zoom_in", "whip_right", "circle_open", "film_burn", "slide_left"]
    tx_pool_calm = ["dissolve", "luma_fade", "dissolve", "circle_open", "slide_right"]
    tx_pool = tx_pool_reel if is_reel else (tx_pool_calm if is_doc else ["dissolve", "whip_left", "zoom_in", "whip_right", "luma_fade"])

    out: list[dict[str, str]] = []
    for i, sc in enumerate(scenes_info):
        txt = str(sc.get("script_text") or "").lower()
        has_broll = bool(sc.get("has_broll"))
        has_num = any(ch.isdigit() for ch in txt) or any(w in txt for w in ("percent", "%", "types", "steps", "top", "best", "reason", "mistake", "categories", "difference", "two "))
        is_q = "?" in txt or txt.startswith(("why ", "how ", "what ", "did you", "but did"))

        if i == 0:
            cap = suited_cap if not want_multi_caps else ("hormozi_pop" if not is_doc else "two_tone_editorial")
            plc = fixed_place or "safe_bottom"
            cam = fixed_cam or ("snap_hook_zoom" if not is_doc else "ken_burns_push")
            tx = "none"
        elif i == total - 1:
            cap = suited_cap if not want_multi_caps else ("beast_bold" if is_reel else ("two_tone_editorial" if is_lux else "bold_creator"))
            plc = fixed_place or "safe_bottom"
            cam = fixed_cam or "calm_tripod"
            tx = fixed_tx or ("film_burn" if is_lux else "luma_fade")
        elif has_broll:
            cap = suited_cap if not want_multi_caps else ("glass_pill" if not is_lux else "two_tone_editorial")
            plc = fixed_place or "safe_bottom"
            cam = fixed_cam or "orbit_drift"
            tx = fixed_tx or tx_pool[(i - 1) % len(tx_pool)]
        elif has_num or is_q:
            q_caps = ["hormozi_pop", "stacked_punch", "reel_bounce", "split_accent"]
            cap = suited_cap if not want_multi_caps else (q_caps[i % len(q_caps)] if not is_doc else "two_tone_editorial")
            plc = fixed_place or ("chin_track" if want_multi_caps else "safe_bottom")
            cam = fixed_cam or "punch_zoom"
            tx = fixed_tx or tx_pool[(i - 1) % len(tx_pool)]
        else:
            cap_cycle = ["karaoke_highlight", "glass_pill", "reel_bounce", "two_tone_editorial", "split_accent"] if not is_doc else ["cinema_subtitle", "glass_pill", "two_tone_editorial"]
            cap = suited_cap if not want_multi_caps else cap_cycle[i % len(cap_cycle)]
            plc = fixed_place or "safe_bottom"
            cam_cycle = ["ken_burns_push", "handheld_doc", "punch_zoom", "orbit_drift"] if not is_doc else ["ken_burns_push", "calm_tripod", "orbit_drift"]
            cam = fixed_cam or cam_cycle[i % len(cam_cycle)]
            tx = fixed_tx or tx_pool[(i - 1) % len(tx_pool)]

        out.append({
            "caption_style": cap,
            "caption_placement": plc,
            "camera_style": cam,
            "transition_in": tx,
        })
    return out


def detect_lighting_preset_from_prompt(prompt: str, requested: str = "auto", mood: str = "") -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in LIGHTING_PRESETS if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    rules = [
        (("golden hour", "sunset", "warm rim", "golden rim"), "golden_rim"),
        (("backlit", "silhouette", "shadow lift", "face recovery"), "backlit_recovery"),
        (("chiaroscuro", "moody", "dramatic", "dark studio", "netflix"), "moody_chiaroscuro"),
        (("halation", "film glow", "bloom", "kodak"), "soft_halation"),
        (("night neon", "cyber", "neon"), "night_neon"),
        (("high key", "bright studio", "beauty", "airy"), "high_key_beauty"),
        (("tungsten", "cozy", "indoor warm"), "warm_tungsten"),
        (("industrial", "steel", "cool blue"), "cool_steel"),
        (("tech desk", "saas", "screen", "tutorial"), "crisp_tech_desk"),
        (("documentary", "matte"), "doc_matte"),
        (("commercial", "daylight", "clean"), "daylight_commercial"),
    ]
    for kws, lid in rules:
        if any(k in pl for k in kws):
            return lid
    ml = (mood or "").lower()
    if "backlit" in ml or "underexposed" in ml or "dark_moody" in ml:
        return "backlit_recovery" if "backlit" in ml else "studio_key_lift"
    if "warm" in ml:
        return "golden_rim"
    if "cool" in ml:
        return "crisp_tech_desk"
    return "daylight_commercial"


def detect_focus_mode_from_prompt(prompt: str, requested: str = "auto") -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in FOCUS_MODES if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    rules = [
        (("rack focus out", "focus to background", "pull out focus"), "rack_focus_out"),
        (("rack focus", "focus pull"), "rack_focus_in"),
        (("bokeh", "shallow depth", "blur background", "portrait mode"), "subject_bokeh"),
        (("tilt shift", "miniature"), "tilt_shift_mini"),
        (("eye clarity", "sharp eyes", "eye pop"), "eye_sharp_pop"),
        (("rule of thirds left", "thirds left"), "rule_of_thirds_left"),
        (("rule of thirds right", "thirds right"), "rule_of_thirds_right"),
        (("protect top", "top badge"), "top_badge_locked"),
        (("product center", "unboxing"), "product_center"),
        (("full frame", "no reframe"), "wide_full_frame"),
    ]
    for kws, fid in rules:
        if any(k in pl for k in kws):
            return fid
    return "auto"


def get_public_presets() -> dict[str, Any]:
    return {
        "caption_styles": CAPTION_STYLES,
        "caption_types": CAPTION_TYPES,
        "caption_placements": CAPTION_PLACEMENTS,
        "camera_styles": CAMERA_STYLES,
        "focus_modes": FOCUS_MODES,
        "transition_styles": TRANSITION_STYLES,
        "animation_presets": ANIMATION_PRESETS,
        "lighting_presets": LIGHTING_PRESETS,
        "broll_layouts": BROLL_LAYOUTS,
        "blueprints": REEL_BLUEPRINTS,
    }
