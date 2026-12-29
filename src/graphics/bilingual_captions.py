#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Bilingual / Code-Switched Caption Engine
(English, Devanagari Hindi, Romanized Hinglish & Mixed Scripts).

100% local, zero AI tokens, zero fabricated translations.
  1. Detects script mix automatically (`latin`, `devanagari`, `hinglish_roman`, `mixed`).
  2. Smart phrase line-breaking that NEVER awkwardly splits numbers from units
     (e.g. `40%`, `5 years`) or trailing Hindi postpositions (`ka`, `ke`, `ki`,
     `mein`, `se`, `ko`, `par`, `aur`, `hai`).
  3. Supports modes: `auto`, `single_roman`, `single_native`, `dual_line`.
  4. Applies client glossary/spelling fixes cleanly without fabricating translations.

Usage:
  python ovs.py bilingual --transcript transcript.json --mode auto --out bilingual_caps.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
HINGLISH_MARKERS = {
    "aap", "aapka", "aapki", "aapke", "abhi", "acha", "accha", "agar", "aur",
    "bahut", "bhai", "bhi", "dekho", "fayda", "galti", "hai", "hain", "hamara",
    "hum", "iska", "iski", "isme", "isko", "jab", "jaise", "kaise", "kar", "karo",
    "karte", "karna", "kya", "kyunki", "lekin", "matlab", "mein", "mera", "meri",
    "nahi", "namaste", "pehle", "phir", "raha", "rahi", "sabse", "samasya",
    "sirf", "toh", "wala", "wale", "wali", "yaha", "yeh", "zyada",
}
NO_BREAK_AFTER = {
    "a", "an", "the", "of", "in", "on", "to", "for", "with", "by", "at",
    "is", "are", "was", "very", "no", "not", "our", "your",
    "aur", "ya", "ka", "ke", "ki", "ko", "se", "mein", "par", "bhi", "sirf",
}
UNIT_RE = re.compile(r"^(%|x|yrs?|years?|hrs?|hours?|mins?|sec|mm|cm|kg|g|gb|mb|k|4k|8k|fps|hz|w|db)$", re.I)


def detect_script_profile(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {"script": "latin", "devanagari_chars": 0, "hinglish_hits": 0, "recommended_mode": "single_roman"}
    deva_count = len(DEVANAGARI_RE.findall(raw))
    latin_words = re.findall(r"[a-zA-Z]+", raw.lower())
    hinglish_hits = sum(1 for w in latin_words if w in HINGLISH_MARKERS)

    if deva_count > 0 and len(latin_words) >= 2:
        return {"script": "mixed", "devanagari_chars": deva_count, "hinglish_hits": hinglish_hits, "recommended_mode": "dual_line"}
    if deva_count > 0:
        return {"script": "devanagari", "devanagari_chars": deva_count, "hinglish_hits": 0, "recommended_mode": "single_native"}
    if hinglish_hits >= 2:
        return {"script": "hinglish_roman", "devanagari_chars": 0, "hinglish_hits": hinglish_hits, "recommended_mode": "single_roman"}
    return {"script": "latin", "devanagari_chars": 0, "hinglish_hits": hinglish_hits, "recommended_mode": "single_roman"}


def smart_wrap_caption(text: str, *, max_words_per_line: int = 4, max_lines: int = 2) -> list[str]:
    """Wrap caption text cleanly without splitting numbers+units or dangling prepositions."""
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    if not words:
        return []
    lines: list[str] = []
    cur: list[str] = []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else ""
        nxt_clean = nxt.strip(".,;:!?\"'()")
        # Avoid breaking between a number and its unit or after short connector words
        glue_next = (
            (any(c.isdigit() for c in w) and bool(UNIT_RE.match(nxt_clean)))
            or (re.sub(r"\W", "", w).lower() in NO_BREAK_AFTER and len(cur) < max_words_per_line + 1)
        )
        if len(cur) >= max_words_per_line and not glue_next and nxt and len(lines) < max_lines - 1:
            lines.append(" ".join(cur))
            cur = []
    if cur:
        lines.append(" ".join(cur))
    return lines


def format_bilingual_segments(
    segments: list[dict[str, Any]],
    *,
    mode: str = "auto",
    max_words_per_line: int = 4,
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    full_text = " ".join(str(s.get("text") or "") for s in segments)
    profile = detect_script_profile(full_text)
    eff_mode = profile["recommended_mode"] if mode == "auto" else mode
    g = glossary or {}

    formatted: list[dict[str, Any]] = []
    for s in segments:
        txt = str(s.get("text") or "").strip()
        if not txt:
            continue
        for wrong, right in g.items():
            txt = re.sub(rf"\b{re.escape(wrong)}\b", right, txt, flags=re.I)
        lines = smart_wrap_caption(txt, max_words_per_line=max_words_per_line)
        formatted.append({
            "start": round(float(s.get("start") or 0.0), 3),
            "end": round(float(s.get("end") or 0.0), 3),
            "primary_lines": lines,
            "secondary_line": str(s.get("translation") or "").strip() if eff_mode == "dual_line" else "",
            "has_devanagari": bool(DEVANAGARI_RE.search(txt)),
        })

    return {
        "script_profile": profile,
        "mode": eff_mode,
        "line_count": len(formatted),
        "font_stack_hint": (
            '"Noto Sans Devanagari", "Inter", sans-serif'
            if profile["script"] in ("devanagari", "mixed")
            else '"Inter", sans-serif'
        ),
        "segments": formatted,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Bilingual / Hinglish Caption Formatter.")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--mode", choices=["auto", "single_roman", "single_native", "dual_line"], default="auto")
    ap.add_argument("--max-words", type=int, default=4)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    data = json.loads(Path(args.transcript).read_text(encoding="utf-8-sig"))
    res = format_bilingual_segments(data.get("segments") or [], mode=args.mode, max_words_per_line=args.max_words)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
