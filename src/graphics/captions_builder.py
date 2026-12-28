#!/usr/bin/env python3
"""
Modern 4K Multi-Style Caption & Subtitle Builder v2 (zero AI tokens, 100% local).
Supports 8 editorial/creator styles scaling crisply across 9:16, 16:9 & 1:1 in 1080p & 4K,
outputs BOTH HyperFrames animated HTML AND direct FFmpeg burn-in styled .ass subtitles!

Styles:
  editorial_frameless (default) | cinema_subtitle | bold_creator | karaoke_highlight
  minimal_mono | split_accent | typewriter_doc | stacked_punch

Usage:
  python ovs.py captions --transcript transcript.json --out captions.html --style editorial_frameless --res 4k --aspect 9:16
  python ovs.py captions --transcript transcript.json --out captions.html --ass-out captions.ass --safe-zones safe_zones.json
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path

STYLES = [
    "editorial_frameless",
    "cinema_subtitle",
    "bold_creator",
    "karaoke_highlight",
    "minimal_mono",
    "split_accent",
    "typewriter_doc",
    "stacked_punch",
    "hormozi_pop",
    "beast_bold",
    "glass_pill",
    "neon_glow",
    "two_tone_editorial",
    "outline_ghost",
    "reel_bounce",
]

RES_MAP = {
    ("1080p", "9:16"): (1080, 1920),
    ("1080p", "16:9"): (1920, 1080),
    ("1080p", "1:1"):  (1080, 1080),
    ("4k", "9:16"):    (2160, 3840),
    ("4k", "16:9"):    (3840, 2160),
    ("4k", "1:1"):     (2160, 2160),
}

STOP_WORDS = {
    "a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "and", "or", "but", "is", "are", "was",
    "were", "be", "by", "as", "it", "its", "this", "that", "these", "those", "if", "so", "we", "you", "your",
    "i", "my", "our", "from", "into", "do", "did", "does", "would", "could", "should", "will", "can", "have", "has",
}

STYLE_CSS = {
    "editorial_frameless": {
        "max_words": 4, "font_mul": 1.00, "upper": False, "bg": "transparent",
        "text_col": "rgba(250,250,252,0.97)", "shadow": "0 4px 18px rgba(0,0,0,0.82), 0 1px 4px rgba(0,0,0,0.95)",
        "weight": 700, "key_weight": 900, "tracking": "-0.025em", "underline": True,
    },
    "cinema_subtitle": {
        "max_words": 7, "font_mul": 0.78, "upper": False, "bg": "transparent",
        "text_col": "#f5f2ea", "shadow": "0 3px 14px rgba(0,0,0,0.92), 0 0 2px rgba(0,0,0,0.95)",
        "weight": 500, "key_weight": 600, "tracking": "0.015em", "underline": False,
    },
    "bold_creator": {
        "max_words": 3, "font_mul": 1.24, "upper": True, "bg": "transparent",
        "text_col": "#ffffff", "shadow": "0 6px 0 rgba(0,0,0,0.85), 0 10px 28px rgba(0,0,0,0.72)",
        "weight": 900, "key_weight": 900, "tracking": "-0.035em", "underline": False,
    },
    "karaoke_highlight": {
        "max_words": 5, "font_mul": 0.96, "upper": False, "bg": "rgba(10,13,18,0.42)",
        "text_col": "rgba(241,245,249,0.58)", "shadow": "0 3px 12px rgba(0,0,0,0.75)",
        "weight": 700, "key_weight": 800, "tracking": "-0.02em", "underline": False,
    },
    "minimal_mono": {
        "max_words": 5, "font_mul": 0.72, "upper": False, "bg": "rgba(8,10,14,0.34)",
        "text_col": "#e2e8f0", "shadow": "0 2px 10px rgba(0,0,0,0.7)",
        "weight": 500, "key_weight": 700, "tracking": "0.04em", "underline": True,
    },
    "split_accent": {
        "max_words": 4, "font_mul": 1.04, "upper": False, "bg": "transparent",
        "text_col": "rgba(248,250,252,0.94)", "shadow": "0 4px 16px rgba(0,0,0,0.82)",
        "weight": 400, "key_weight": 900, "tracking": "-0.02em", "underline": True,
    },
    "typewriter_doc": {
        "max_words": 6, "font_mul": 0.84, "upper": False, "bg": "rgba(9,12,17,0.30)",
        "text_col": "#f1f5f9", "shadow": "0 2px 10px rgba(0,0,0,0.8)",
        "weight": 500, "key_weight": 700, "tracking": "0.01em", "underline": False,
    },
    "stacked_punch": {
        "max_words": 3, "font_mul": 1.18, "upper": True, "bg": "transparent",
        "text_col": "rgba(248,250,252,0.92)", "shadow": "0 6px 22px rgba(0,0,0,0.88)",
        "weight": 700, "key_weight": 900, "tracking": "-0.03em", "underline": True,
    },
    "hormozi_pop": {
        "max_words": 3, "font_mul": 1.28, "upper": True, "bg": "transparent",
        "text_col": "#ffffff", "shadow": "0 5px 0 rgba(0,0,0,0.92), 0 10px 26px rgba(0,0,0,0.75)",
        "weight": 900, "key_weight": 900, "tracking": "-0.02em", "underline": False,
    },
    "beast_bold": {
        "max_words": 2, "font_mul": 1.38, "upper": True, "bg": "transparent",
        "text_col": "#ffffff", "shadow": "0 6px 0 #000000, 0 0 22px rgba(0,0,0,0.85)",
        "weight": 900, "key_weight": 900, "tracking": "-0.03em", "underline": False,
    },
    "glass_pill": {
        "max_words": 4, "font_mul": 0.90, "upper": False, "bg": "rgba(12,16,24,0.68)",
        "text_col": "#f8fafc", "shadow": "0 4px 18px rgba(0,0,0,0.45)",
        "weight": 700, "key_weight": 800, "tracking": "-0.015em", "underline": False,
    },
    "neon_glow": {
        "max_words": 3, "font_mul": 1.12, "upper": True, "bg": "transparent",
        "text_col": "#e0f2fe", "shadow": "0 0 14px rgba(56,189,248,0.95), 0 4px 18px rgba(0,0,0,0.9)",
        "weight": 800, "key_weight": 900, "tracking": "0.02em", "underline": False,
    },
    "two_tone_editorial": {
        "max_words": 4, "font_mul": 0.98, "upper": False, "bg": "transparent",
        "text_col": "#f8f4ec", "shadow": "0 4px 16px rgba(0,0,0,0.85)",
        "weight": 600, "key_weight": 900, "tracking": "-0.01em", "underline": True,
    },
    "outline_ghost": {
        "max_words": 3, "font_mul": 1.32, "upper": True, "bg": "transparent",
        "text_col": "rgba(255,255,255,0.08)", "shadow": "0 4px 16px rgba(0,0,0,0.6)",
        "weight": 900, "key_weight": 900, "tracking": "0.02em", "underline": False,
    },
    "reel_bounce": {
        "max_words": 3, "font_mul": 1.22, "upper": False, "bg": "transparent",
        "text_col": "#ffffff", "shadow": "0 5px 18px rgba(0,0,0,0.88)",
        "weight": 800, "key_weight": 900, "tracking": "-0.025em", "underline": False,
    },
}


def clean_word(w: str) -> str:
    return re.sub(r"[^\w'-]", "", w).lower()


def hex_to_ass_bgr(hx: str, alpha: str = "00") -> str:
    h = hx.strip().lstrip("#")
    if len(h) != 6:
        return f"&H{alpha}FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha}{b.upper()}{g.upper()}{r.upper()}"


def fmt_ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def chunk_words(words: list[dict], max_words: int = 4, gap_split: float = 0.28) -> list[list[dict]]:
    groups: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        txt = (w.get("word") or "").strip()
        if not txt:
            continue
        if cur:
            gap = float(w["start"]) - float(cur[-1]["end"])
            prev_end = cur[-1]["text"].endswith((".", "?", "!"))
            if len(cur) >= max_words or gap >= gap_split or prev_end:
                groups.append(cur)
                cur = []
        cur.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})
    if cur:
        groups.append(cur)
    return groups


def _resolve_safe_y(height: int, aspect: str, safe_zones_path: Path | None) -> int:
    default_ratio = 0.72 if aspect == "9:16" else (0.82 if aspect == "16:9" else 0.78)
    if safe_zones_path and safe_zones_path.exists():
        try:
            sz = json.loads(safe_zones_path.read_text(encoding="utf-8"))
            y_val = sz.get("recommended_caption_y")
            ref_h = sz.get("height") or 1920
            if y_val:
                scaled = int(round(float(y_val) * (height / float(ref_h))))
                return max(int(height * 0.58), min(int(height * 0.88), scaled))
        except Exception:
            pass
    return int(round(height * default_ratio))


def _ass_style_row(
    style_name: str,
    style: str,
    w: int,
    h: int,
    accent: str,
    safe_y: int,
    pc: dict | None = None,
) -> tuple[str, str]:
    cfg = STYLE_CSS.get(style) or STYLE_CSS["editorial_frameless"]
    scale = min(w, h) / 1080.0
    fs = int(round(58 * cfg["font_mul"] * scale))
    # Broadcast-grade readability: strong dark outlines & shadows so white text pops even on white shirts!
    outline = (
        round(5.4 * scale, 1) if style in ("beast_bold", "hormozi_pop", "outline_ghost")
        else (round(4.0 * scale, 1) if style in ("bold_creator", "stacked_punch", "reel_bounce", "neon_glow")
              else (round(10.0 * scale, 1) if style in ("glass_pill", "minimal_mono", "karaoke_highlight", "typewriter_doc", "cinema_subtitle")
                    else round(3.4 * scale, 1)))
    )
    shadow = (
        round(4.0 * scale, 1) if style in ("hormozi_pop", "beast_bold", "bold_creator")
        else (0.0 if style in ("outline_ghost", "glass_pill", "minimal_mono", "karaoke_highlight", "typewriter_doc", "cinema_subtitle")
              else round(3.0 * scale, 1))
    )
    # BorderStyle=3 adds a sleek opaque/translucent dark pill box around text for zero-bleed legibility!
    border_style = 3 if style in ("minimal_mono", "glass_pill", "karaoke_highlight", "typewriter_doc", "cinema_subtitle") else 1
    pc = pc or {}
    align = int(pc.get("alignment", 2))
    margin_v = int(pc.get("margin_v", max(int(56 * scale), h - safe_y - fs)))
    margin_l = int(pc.get("margin_l", int(70 * scale)))
    margin_r = int(pc.get("margin_r", int(70 * scale)))
    angle = int(pc.get("angle", 0))
    font_name = (
        "Consolas" if style == "minimal_mono"
        else ("Georgia" if style in ("cinema_subtitle", "two_tone_editorial")
              else ("Impact" if style in ("hormozi_pop", "beast_bold", "outline_ghost")
                    else ("Segoe UI" if style in ("glass_pill", "editorial_frameless", "split_accent", "reel_bounce") else "Arial")))
    )
    prim = (
        "&HF0FFFFFF" if style == "outline_ghost"
        else ("&H00EAF2F5" if style == "cinema_subtitle" else ("&H00F8F4EC" if style == "two_tone_editorial" else "&H00FFFFFF"))
    )
    out_col = (
        "&H00FFFFFF" if style == "outline_ghost"
        else ("&H00FFCC38" if style == "neon_glow"
              else ("&H62090D16" if style in ("glass_pill", "karaoke_highlight", "typewriter_doc", "cinema_subtitle")
                    else ("&H52090D16" if style == "minimal_mono" else "&H00090C11")))
    )
    back_col = "&H92090D16" if border_style == 3 else "&H98000000"
    bold = -1 if (cfg["weight"] >= 600 or style in ("editorial_frameless", "split_accent")) else 0
    row = f"Style: {style_name},{font_name},{fs},{prim},{hex_to_ass_bgr(accent)},{out_col},{back_col},{bold},0,0,0,100,100,0,{angle},{border_style},{outline},{shadow},{align},{margin_l},{margin_r},{margin_v},1"
    # High-visibility keyword highlight color (guaranteed bright on dark stroke/box!)
    hi_hex = (
        "#facc15" if style == "hormozi_pop"
        else ("#4ade80" if style == "beast_bold"
              else ("#38bdf8" if style in ("neon_glow", "minimal_mono")
                    else ("#f5c96a" if style in ("two_tone_editorial", "cinema_subtitle", "karaoke_highlight")
                          else accent)))
    )
    acc_tag = hex_to_ass_bgr(hi_hex)
    return row, acc_tag


def _format_ass_dialogue(grp: list[dict], style: str, acc_tag: str, align: int, hook_center: bool, start_s: float) -> str:
    # Keep hook emphasis crisp & slightly enlarged without jumping right across the speaker's eyes/mouth!
    pos_prefix = "{\\fscx112\\fscy112}" if (hook_center and start_s < 3.2) else ""
    hi_idx = max(range(len(grp)), key=lambda idx: len(clean_word(grp[idx]["text"]))) if grp else 0
    if style == "karaoke_highlight":
        parts = [f"{{\\kf{max(10, int(round((wd['end'] - wd['start']) * 100)))}}}{wd['text']}" for wd in grp]
        txt = pos_prefix + "{\\fad(50,60)}" + " ".join(parts)
    elif style in ("hormozi_pop", "beast_bold"):
        anim = "{\\fscx78\\fscy78\\t(0,85,\\fscx114\\fscy114)\\t(85,165,\\fscx100\\fscy100)}"
        words_up = [wd["text"].upper() for wd in grp]
        parts = [f"{{\\c{acc_tag}}}{w_txt}{{\\c&H00FFFFFF}}" if i == hi_idx else w_txt for i, w_txt in enumerate(words_up)]
        txt = pos_prefix + anim + " ".join(parts)
    elif style == "outline_ghost":
        txt = pos_prefix + "{\\fad(70,70)\\fscx92\\fscy92\\t(0,120,\\fscx100\\fscy100)}" + " ".join(wd["text"].upper() for wd in grp)
    elif style == "reel_bounce":
        parts = [f"{{\\c{acc_tag}\\b1}}{wd['text']}{{\\c&H00FFFFFF}}" if i == hi_idx else wd["text"] for i, wd in enumerate(grp)]
        txt = pos_prefix + "{\\fad(45,60)\\fscx86\\fscy86\\t(0,95,\\fscx109\\fscy109)\\t(95,180,\\fscx100\\fscy100)}" + " ".join(parts)
    elif style == "neon_glow":
        txt = pos_prefix + "{\\fad(80,80)\\blur2}" + " ".join(wd["text"].upper() for wd in grp)
    elif style == "glass_pill":
        parts = [f"{{\\c{acc_tag}\\b1}}{wd['text']}{{\\c&H00FFFFFF}}" if (len(grp) >= 2 and i == hi_idx) else wd["text"] for i, wd in enumerate(grp)]
        txt = pos_prefix + "{\\fad(65,65)}" + " ".join(parts)
    elif style == "two_tone_editorial":
        parts = [f"{{\\b1\\i1\\c{acc_tag}}}{wd['text']}{{\\b0\\i0\\c&H00F8F4EC}}" if i == hi_idx else wd["text"] for i, wd in enumerate(grp)]
        txt = pos_prefix + "{\\fad(75,75)}" + " ".join(parts)
    elif style in ("editorial_frameless", "split_accent"):
        parts = [f"{{\\b1\\c{acc_tag}}}{wd['text']}{{\\c&H00FFFFFF}}" if i == hi_idx else f"{{\\b0}}{wd['text']}" for i, wd in enumerate(grp)]
        txt = pos_prefix + "{\\fad(55,65)\\fscx95\\fscy95\\t(0,110,\\fscx100\\fscy100)}" + " ".join(parts)
    elif style in ("bold_creator", "stacked_punch"):
        parts = [f"{{\\c{acc_tag}}}{wd['text'].upper()}{{\\c&H00FFFFFF}}" if i == hi_idx else wd["text"].upper() for i, wd in enumerate(grp)]
        txt = pos_prefix + "{\\fscx88\\fscy88\\t(0,90,\\fscx108\\fscy108)\\t(90,170,\\fscx100\\fscy100)}" + ("\\N" if style == "stacked_punch" else " ").join(parts)
    else:
        txt = pos_prefix + "{\\fad(60,60)}" + " ".join(wd["text"] for wd in grp)
    if align in (4, 6) and "\\N" not in txt and len(grp) >= 2:
        txt = txt.replace(" ", "\\N", 1)
    return txt.replace("\n", " ")


def write_dynamic_ass(
    transcript_path: str | Path,
    out_ass: Path,
    scene_mix: list[dict],
    w: int,
    h: int,
    accent: str,
    face_box: dict | None = None,
) -> int:
    """Emit ONE multi-style `.ass` switching caption style & placement dynamically per scene!"""
    import spatial_captions
    data = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    words = []
    for seg in data.get("segments", []):
        words.extend(seg.get("words", []))
    if not words:
        return 0
    aspect = "9:16" if h > w else ("1:1" if abs(h - w) < 100 else "16:9")
    safe_y = _resolve_safe_y(h, aspect, None)
    groups = chunk_words(words, max_words=3)
    if not groups:
        return 0

    style_rows: list[str] = []
    meta_by_idx: list[tuple[str, str, str, int, bool]] = []
    for idx, sm in enumerate(scene_mix or [{"caption_style": "editorial_frameless", "caption_placement": "safe_bottom"}]):
        st = str(sm.get("caption_style") or "editorial_frameless")
        if st not in STYLE_CSS:
            st = "editorial_frameless"
        pl = str(sm.get("caption_placement") or "safe_bottom")
        pcfg = spatial_captions.resolve_ass_placement(pl, w, h, face_box)
        sname = f"S{idx}"
        row, acc_tag = _ass_style_row(sname, st, w, h, accent, safe_y, pcfg)
        style_rows.append(row)
        meta_by_idx.append((sname, st, acc_tag, int(pcfg.get("alignment", 2)), bool(pcfg.get("hook_center", False))))

    header = f"""[Script Info]
Title: Open Video Studio (Dynamic Auto Multi-Mix)
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
""" + "\n".join(style_rows) + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"

    lines = [header]
    for grp in groups:
        s, e = grp[0]["start"], max(grp[0]["start"] + 0.35, grp[-1]["end"] + 0.1)
        mid = (s + e) * 0.5
        # Pick matching scene slot by time range
        chosen = 0
        for idx, sm in enumerate(scene_mix):
            if float(sm.get("start", 0.0)) <= mid <= float(sm.get("end", 99999.0)):
                chosen = idx
                break
        sname, st, acc_tag, align, hc = meta_by_idx[min(chosen, len(meta_by_idx) - 1)]
        txt = _format_ass_dialogue(grp, st, acc_tag, align, hc, s)
        lines.append(f"Dialogue: 0,{fmt_ass_time(s)},{fmt_ass_time(e)},{sname},,0,0,0,,{txt}")
    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(groups)


def write_styled_ass(
    groups: list[list[dict]],
    out_ass: Path,
    style: str,
    w: int,
    h: int,
    accent: str,
    safe_y: int,
    placement_cfg: dict | None = None,
) -> None:
    cfg = STYLE_CSS[style]
    scale = min(w, h) / 1080.0
    fs = int(round(56 * cfg["font_mul"] * scale))
    outline = (
        round(4.6 * scale, 1) if style in ("beast_bold", "hormozi_pop", "outline_ghost")
        else (round(2.8 * scale, 1) if style in ("bold_creator", "stacked_punch", "reel_bounce", "neon_glow") else round(1.8 * scale, 1))
    )
    shadow = round(3.0 * scale, 1) if style in ("hormozi_pop", "beast_bold") else (0.0 if style == "outline_ghost" else round(2.2 * scale, 1))
    border_style = 3 if style in ("minimal_mono", "glass_pill") else 1
    pc = placement_cfg or {}
    align = int(pc.get("alignment", 2))
    margin_v = int(pc.get("margin_v", max(int(40 * scale), h - safe_y - fs)))
    margin_l = int(pc.get("margin_l", int(70 * scale)))
    margin_r = int(pc.get("margin_r", int(70 * scale)))
    angle = int(pc.get("angle", 0))
    hook_center = bool(pc.get("hook_center", False))
    font_name = (
        "Consolas" if style == "minimal_mono"
        else ("Georgia" if style in ("cinema_subtitle", "two_tone_editorial")
              else ("Impact" if style in ("hormozi_pop", "beast_bold", "outline_ghost") else "Arial"))
    )
    prim = (
        "&HF0FFFFFF" if style == "outline_ghost"
        else ("&H00EAF2F5" if style == "cinema_subtitle" else ("&H00ECF4FA" if style == "two_tone_editorial" else "&H00FFFFFF"))
    )
    out_col = (
        "&H00FFFFFF" if style == "outline_ghost"
        else ("&H00FFCC38" if style == "neon_glow" else ("&H00000000" if style in ("hormozi_pop", "beast_bold") else "&H00090C11"))
    )
    back_col = "&H900D1119" if style == "glass_pill" else "&H80090C11"
    bold = -1 if cfg["weight"] >= 700 else 0
    header = f"""[Script Info]
Title: Open Video Studio ({style})
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{fs},{prim},{hex_to_ass_bgr(accent)},{out_col},{back_col},{bold},0,0,0,100,100,0,{angle},{border_style},{outline},{shadow},{align},{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.rstrip()]
    acc_tag = hex_to_ass_bgr("#facc15" if style == "hormozi_pop" else ("#4ade80" if style == "beast_bold" else accent))
    for gi, grp in enumerate(groups):
        s, e = grp[0]["start"], max(grp[0]["start"] + 0.35, grp[-1]["end"] + 0.1)
        pos_prefix = "{\\an5\\fscx125\\fscy125}" if (hook_center and s < 3.2) else ""
        if style == "karaoke_highlight":
            parts = []
            for wd in grp:
                cs = max(8, int(round((wd["end"] - wd["start"]) * 100)))
                parts.append(f"{{\\k{cs}}}{wd['text']}")
            txt = pos_prefix + " ".join(parts)
        elif style in ("hormozi_pop", "beast_bold"):
            anim = "{\\fscx82\\fscy82\\t(0,95,\\fscx112\\fscy112)\\t(95,180,\\fscx100\\fscy100)}"
            words_up = [wd["text"].upper() for wd in grp]
            hi_idx = max(range(len(words_up)), key=lambda idx: len(words_up[idx]))
            parts = [
                f"{{\\c{acc_tag}}}{w_txt}{{\\c&H00FFFFFF}}" if i == hi_idx else w_txt
                for i, w_txt in enumerate(words_up)
            ]
            txt = pos_prefix + anim + " ".join(parts)
        elif style == "outline_ghost":
            anim = "{\\fad(70,70)\\fscx92\\fscy92\\t(0,120,\\fscx100\\fscy100)}"
            txt = pos_prefix + anim + " ".join(wd["text"].upper() for wd in grp)
        elif style == "reel_bounce":
            anim = "{\\fad(45,65)\\fscx88\\fscy88\\t(0,110,\\fscx106\\fscy106)\\t(110,190,\\fscx100\\fscy100)}"
            parts = [f"{{\\c{acc_tag}}}{wd['text']}{{\\c&H00FFFFFF}}" if i == len(grp) - 1 else wd["text"] for i, wd in enumerate(grp)]
            txt = pos_prefix + anim + " ".join(parts)
        elif style == "neon_glow":
            anim = "{\\fad(90,90)\\blur2}"
            txt = pos_prefix + anim + " ".join(wd["text"].upper() for wd in grp)
        elif style == "glass_pill":
            anim = "{\\fad(75,75)}"
            txt = pos_prefix + anim + " ".join(wd["text"] for wd in grp)
        elif style == "two_tone_editorial":
            parts = [f"{{\\b1\\c{acc_tag}}}{wd['text']}{{\\b0\\c&H00ECF4FA}}" if i == len(grp) - 1 else wd["text"] for i, wd in enumerate(grp)]
            txt = pos_prefix + "{\\fad(80,80)}" + " ".join(parts)
        elif style in ("bold_creator", "stacked_punch"):
            txt = " ".join(wd["text"].upper() for wd in grp)
            if len(grp) >= 2:
                parts = [f"{{\\c{acc_tag}}}{wd['text'].upper()}{{\\c}}" if i == len(grp) - 1 else wd["text"].upper() for i, wd in enumerate(grp)]
                txt = ("\\N" if style == "stacked_punch" else " ").join(parts)
            txt = pos_prefix + txt
        else:
            txt = pos_prefix + " ".join(wd["text"] for wd in grp)
        # Stack vertically for side column placements
        if align in (4, 6) and "\\N" not in txt and len(grp) >= 2:
            txt = txt.replace(" ", "\\N", 1)
        txt = txt.replace("\n", " ")
        lines.append(f"Dialogue: 0,{fmt_ass_time(s)},{fmt_ass_time(e)},Default,,0,0,0,,{txt}")
    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_html(
    transcript_path: str | Path,
    out_html: str | Path,
    comp_id: str = "captions-kinetic",
    accent: str = "#f5c96a",
    accent2: str = "#ff6b6b",
    keywords: list[str] | None = None,
    safe_y: int | None = None,
    style: str = "editorial_frameless",
    res: str = "4k",
    aspect: str = "9:16",
    safe_zones_path: Path | None = None,
    ass_out: Path | None = None,
    placement_cfg: dict | None = None,
) -> dict:
    if style not in STYLE_CSS:
        raise ValueError(f"Unknown caption style '{style}'. Choices: {', '.join(STYLES)}")
    cfg = STYLE_CSS[style]
    w, h = RES_MAP.get((res.lower(), aspect), (2160, 3840))
    scale = min(w, h) / 1080.0
    sy = safe_y if safe_y is not None else _resolve_safe_y(h, aspect, safe_zones_path)

    data = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    words = []
    for seg in data.get("segments", []):
        words.extend(seg.get("words", []))
    if not words:
        raise ValueError("transcript.json contains no word-level timestamps")

    kw_set = {k.strip().lower() for k in (keywords or []) if k.strip()}
    groups = chunk_words(words, max_words=int(cfg["max_words"]))

    # CPS readability check
    cps_warnings = []
    for gi, grp in enumerate(groups, 1):
        dur = max(0.25, grp[-1]["end"] - grp[0]["start"])
        chars = len(" ".join(wd["text"] for wd in grp))
        if chars / dur > 21.0:
            cps_warnings.append(f"Group {gi}: {chars/dur:.1f} CPS")

    fs_base = int(round(46 * cfg["font_mul"] * scale))
    fs_key = int(round(56 * cfg["font_mul"] * scale))
    pad_y, pad_x = (int(10 * scale), int(22 * scale)) if cfg["bg"] != "transparent" else (0, 0)
    font_family = (
        '"IBM Plex Mono", "Consolas", monospace' if style == "minimal_mono"
        else ('"Georgia", "Noto Serif", "Noto Sans Devanagari", serif' if style == "cinema_subtitle"
              else '"Inter", "Noto Sans", "Noto Sans Devanagari", "Noto Sans Arabic", sans-serif')
    )
    txt_transform = "uppercase" if cfg["upper"] else "none"
    flex_dir = "column" if style == "stacked_punch" else "row"

    divs = []
    seq_js = []
    for gi, grp in enumerate(groups, 1):
        gs = max(0.06, grp[0]["start"])
        ge = max(gs + 0.35, grp[-1]["end"] + 0.14)
        spans = []
        w_meta = []
        for wi, wd in enumerate(grp):
            wid, bid = f"kw_{gi}_{wi}", f"kb_{gi}_{wi}"
            cw = clean_word(wd["text"])
            is_key = (cw in kw_set) or (style in ("split_accent", "stacked_punch", "bold_creator") and wi == len(grp) - 1) or (len(cw) >= 7 and cw not in STOP_WORDS and wi == len(grp) - 1)
            safe_txt = html.escape(wd["text"])
            if is_key and style != "cinema_subtitle":
                cls = "w key" if (gi % 3 != 0) else "w key-alt"
                bar_html = f'<span id="{bid}" class="w-bar"></span>' if cfg["underline"] else ""
                spans.append(f'<span id="{wid}" class="{cls}">{safe_txt}{bar_html}</span>')
                w_meta.append([f"#{wid}", round(max(gs, wd["start"]), 3), f"#{bid}" if cfg["underline"] else ""])
            else:
                spans.append(f'<span id="{wid}" class="w">{safe_txt}</span>')
                w_meta.append([f"#{wid}", round(max(gs, wd["start"]), 3), ""])
        cursor = '<span class="tw-cursor"></span>' if style == "typewriter_doc" else ""
        divs.append(f'    <div id="kg_{gi}" class="cap-group">{"".join(spans)}{cursor}</div>')
        seq_js.append([f"#kg_{gi}", round(gs, 3), round(ge, 3), w_meta])

    doc = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; pointer-events: none; overflow: visible; }}
    .cap-group {{
      position: absolute; left: 0; right: 0; top: {sy}px; margin: 0 auto;
      width: fit-content; max-width: {int(w * 0.88)}px; padding: {pad_y}px {pad_x}px;
      display: flex; flex-direction: {flex_dir}; flex-wrap: wrap; justify-content: center; align-items: baseline;
      gap: {int(6*scale)}px {int(14*scale)}px; text-align: center; border-radius: {int(10*scale)}px;
      background: {cfg["bg"]}; opacity: 0; visibility: hidden; overflow: visible;
    }}
    .w {{
      position: relative; display: inline-block;
      font-family: {font_family}; font-weight: {cfg["weight"]}; font-size: {fs_base}px;
      line-height: 1.08; letter-spacing: {cfg["tracking"]}; text-transform: {txt_transform};
      color: {cfg["text_col"]}; text-shadow: {cfg["shadow"]};
    }}
    .w.key {{ font-weight: {cfg["key_weight"]}; font-size: {fs_key}px; color: {accent}; }}
    .w.key-alt {{ font-weight: {cfg["key_weight"]}; font-size: {fs_key}px; color: {accent2}; }}
    .w-bar {{
      position: absolute; left: 0; right: 0; bottom: -{int(5*scale)}px; height: {max(3, int(4*scale))}px;
      border-radius: 2px; background: {accent}; transform-origin: left center;
    }}
    .key-alt .w-bar {{ background: {accent2}; }}
    .tw-cursor {{ display: inline-block; width: {max(2, int(3*scale))}px; height: {int(fs_base*0.92)}px; background: {accent}; margin-left: {int(6*scale)}px; vertical-align: -4px; }}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="{w}" data-height="{h}" data-style="{style}">
{chr(10).join(divs)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const seq = {json.dumps(seq_js)};
    const activeStyle = "{style}";
    for (const [grp, s, e, words] of seq) {{
      tl.set(grp, {{ visibility: "visible", opacity: 0, y: {int(10*scale)} }}, s);
      tl.to(grp, {{ opacity: 1, y: 0, duration: activeStyle === "cinema_subtitle" ? 0.24 : 0.14, ease: "power3.out" }}, s);
      for (const [ws, wt, bar] of words) {{
        const pop = activeStyle === "bold_creator" ? 1.08 : (activeStyle === "karaoke_highlight" ? 1.03 : 1.0);
        const startOp = activeStyle === "typewriter_doc" ? 0.0 : (activeStyle === "karaoke_highlight" ? 0.45 : 0.72);
        tl.fromTo(ws, {{ opacity: startOp, scale: pop === 1.0 ? 0.97 : 0.92 }}, {{ opacity: 1, scale: pop, duration: 0.16, ease: "power3.out" }}, wt);
        if (pop > 1.0) tl.to(ws, {{ scale: 1.0, duration: 0.14, ease: "power2.out" }}, wt + 0.16);
        if (bar) tl.fromTo(bar, {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.24, ease: "power3.out" }}, wt + 0.04);
      }}
      tl.to(grp, {{ opacity: 0, y: -{int(6*scale)}, duration: 0.14, ease: "power2.in" }}, Math.max(s + 0.20, e - 0.14));
      tl.set(grp, {{ opacity: 0, visibility: "hidden" }}, e);
    }}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{comp_id}"] = tl;
  </script>
</template>
"""
    out_p = Path(out_html)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(doc, encoding="utf-8")
    if ass_out:
        write_styled_ass(groups, ass_out, style, w, h, accent, sy, placement_cfg=placement_cfg)
    print(f"CAPTIONS_OK: style={style} res={w}x{h} groups={len(groups)} cps_warns={len(cps_warnings)} -> {out_p}")
    return {"style": style, "resolution": f"{w}x{h}", "groups": len(groups), "cps_warnings": cps_warnings, "html": str(out_p), "ass": str(ass_out) if ass_out else ""}


def main() -> None:
    ap = argparse.ArgumentParser(description="Modern 4K multi-style captions & styled .ass builder.")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ass-out", default="", help="Optional styled .ass subtitle output for direct FFmpeg burn-in")
    ap.add_argument("--style", default="editorial_frameless", choices=STYLES)
    ap.add_argument("--res", default="4k", choices=["1080p", "4k"])
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--comp-id", default="captions-kinetic")
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--accent2", default="#ff6b6b")
    ap.add_argument("--keywords", default="")
    ap.add_argument("--safe-y", type=int, default=None)
    ap.add_argument("--safe-zones", default="", help="Optional YuNet safe_zones.json")
    args = ap.parse_args()
    kws = [k for k in args.keywords.split(",") if k.strip()]
    build_html(
        args.transcript, args.out, args.comp_id, args.accent, args.accent2, kws,
        args.safe_y, args.style, args.res, args.aspect,
        Path(args.safe_zones) if args.safe_zones else None,
        Path(args.ass_out) if args.ass_out else None,
    )


if __name__ == "__main__":
    main()
