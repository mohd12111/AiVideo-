#!/usr/bin/env python3
"""
Built-In Free Script & Narrative Beat Analyzer + Auto-Director Plan Builder (zero AI tokens).
Reads offline transcript.json (faster-whisper) OR plain script.txt / brief.json:
  - Segments narrative beats: hook, problem, context, demo_steps, benefit, proof, offer, cta
  - Flags weak greetings, filler words (um/uh/like/basically), missing CTA, WPM pace
  - Extracts ONLY real spoken/written numbers & power keywords (zero fabricated claims!)
  - Matches spoken nouns to B-roll filenames inside clients/<client>/assets/
  - Combines with content_intel.json -> outputs editable edit_plan.json + EDIT_PLAN.md

Usage:
  python ovs.py script-plan promo_01 --client acme_cafe
  python ovs.py script-plan --script script.txt --out-dir out_dir
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import resolve_project  # noqa: E402

BEAT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("cta", re.compile(r"\b(buy|order|shop|click|call|visit|dm|whatsapp|follow|subscribe|comment|link in bio|book|contact|download|sign up|try it|check out|get yours|abhi|sampark)\b", re.I)),
    ("offer", re.compile(r"(\b\d+\s*%\s*off\b|\bdiscount\b|\bsale\b|\bfree shipping\b|\blimited\b|\btoday only\b|\bbundle\b|\bprice\b|\brupees\b|\brs\.?\s*\d+|\$\s*\d+|\boffer\b)", re.I)),
    ("proof", re.compile(r"(\bwarranty\b|\bguarantee\b|\bcertified\b|\biso\b|\byears?\s+(of|experience|warranty)\b|\bcustomers?\b|\bclients?\b|\breviews?\b|\brated\b|\btested\b|\bproven\b)", re.I)),
    ("demo_steps", re.compile(r"\b(step\s*\d|first|second|third|next|then|finally|how to|watch how|let me show|pehle|phir|aakhri)\b", re.I)),
    ("problem", re.compile(r"\b(problem|issue|mistake|stop|wrong|struggle|fail|noise|broken|blur|slow|waste|expensive|why most|don't|never|galti|samasya)\b", re.I)),
    ("benefit", re.compile(r"\b(save|faster|smoother|stronger|better|easy|easier|reduce|boost|increase|energy|quality|durable|long[- ]lasting|quiet|clean|sharp|clear|benefit|fayda)\b", re.I)),
    ("context", re.compile(r"\b(what is|means|basically|actually|used in|inside|for example|like|kya hai|matlab)\b", re.I)),
]
WEAK_HOOK_RE = re.compile(r"^\s*(hi|hello|hey|namaste|good morning|good evening|welcome back|so today|in this video)\b", re.I)
FILLER_RE = re.compile(r"\b(um+|uh+|er+|ah+|hmm+|basically|literally|you know|sort of|kind of|actually|matlab)\b", re.I)
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|x|yrs?|years?|hrs?|hours?|mins?|min|sec|mm|cm|kg|g|gb|mb|k|4k|8k|fps|hz|w|db|₹|\$)?\b", re.I)
STOP_WORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "your", "you", "are", "was", "will", "can",
    "into", "over", "about", "what", "when", "where", "which", "they", "them", "been", "just", "very", "also",
    "more", "most", "some", "than", "then", "here", "there", "our", "all", "not", "but", "how", "why",
    "basically", "literally", "actually", "today", "welcome", "back", "guys", "hello", "because", "come", "look",
    "really", "want", "make", "like", "know", "need", "going", "very",
}


def _load_segments_from_transcript(tpath: Path) -> list[dict[str, Any]]:
    data = json.loads(tpath.read_text(encoding="utf-8-sig"))
    out = []
    for seg in data.get("segments", []):
        txt = str(seg.get("text") or "").strip()
        if txt:
            out.append({"start": round(float(seg.get("start", 0.0)), 2), "end": round(float(seg.get("end", 0.0)), 2), "text": txt})
    return out


def _load_segments_from_script(text: str) -> list[dict[str, Any]]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text) if p.strip()]
    segs = []
    cur = 0.0
    for p in parts:
        # Estimate natural speaking pace (~2.4 words/sec ≈ 144 WPM)
        wc = max(1, len(p.split()))
        dur = round(max(1.2, wc / 2.4), 2)
        segs.append({"start": round(cur, 2), "end": round(cur + dur, 2), "text": p})
        cur += dur
    return segs


def _classify_beat(text: str, idx: int, total: int) -> str:
    if idx == 0:
        for label, pat in BEAT_PATTERNS:
            if label in ("problem", "offer", "benefit") and pat.search(text):
                return "hook"
        return "hook"
    for label, pat in BEAT_PATTERNS:
        if pat.search(text):
            return label
    return "context" if idx < max(1, total // 2) else "benefit"


def _match_broll(beat_text: str, assets_dir: Path | None) -> list[str]:
    if not assets_dir or not assets_dir.exists():
        return []
    tokens = {t.lower() for t in re.findall(r"[a-zA-Z]{4,}", beat_text) if t.lower() not in STOP_WORDS}
    if not tokens:
        return []
    hits = []
    for f in sorted(assets_dir.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".jpg", ".jpeg", ".png", ".webp"}:
            continue
        stem_tokens = set(re.findall(r"[a-zA-Z]{4,}", f.stem.lower()))
        if tokens & stem_tokens:
            hits.append(f.name)
    return hits[:3]


def _extract_keywords(full_text: str, limit: int = 10) -> list[str]:
    counts: dict[str, int] = {}
    for w in re.findall(r"[a-zA-Z]{4,}", full_text.lower()):
        if w in STOP_WORDS:
            continue
        counts[w] = counts.get(w, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [w for w, _ in ranked[:limit]]


def analyze_script(
    segments: list[dict[str, Any]],
    content_intel: dict[str, Any] | None = None,
    assets_dir: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    if not segments:
        raise ValueError("No speech or script text available to analyze.")

    beats: list[dict[str, Any]] = []
    element_cues: list[dict[str, Any]] = []
    fillers_found: list[dict[str, Any]] = []
    real_numbers: list[str] = []
    total_words = 0

    for i, seg in enumerate(segments):
        txt = seg["text"]
        wc = len(txt.split())
        total_words += wc
        beat = _classify_beat(txt, i, len(segments))
        broll = _match_broll(txt, assets_dir)
        nums = [m.group(0).strip() for m in NUMBER_RE.finditer(txt) if any(ch.isdigit() for ch in m.group(0))]
        real_numbers.extend(nums)
        for fm in FILLER_RE.finditer(txt):
            fillers_found.append({"at_sec": seg["start"], "word": fm.group(0)})
        beats.append({**seg, "beat": beat, "words": wc, "matched_broll": broll, "numbers": nums})

        # Suggest grounded, zero-fabricated on-screen element placements
        if i == 0:
            element_cues.append({"at_sec": seg["start"], "element": "chapter_pill", "note": "Opening title/hook card"})
        elif beat == "proof" and nums:
            element_cues.append({"at_sec": seg["start"], "element": "stat_counter", "value": nums[0], "note": txt[:60]})
        elif beat == "offer":
            element_cues.append({"at_sec": seg["start"], "element": "price_anchor", "note": txt[:60]})
        elif beat == "demo_steps":
            element_cues.append({"at_sec": seg["start"], "element": "step_tracker", "note": txt[:60]})
        elif beat == "cta":
            element_cues.append({"at_sec": seg["start"], "element": "cta_endcard", "note": txt[:60]})
        elif broll:
            element_cues.append({"at_sec": seg["start"], "element": "broll_cutaway", "asset": broll[0], "note": f"Match spoken phrase to {broll[0]}"})

    total_dur = max(0.5, segments[-1]["end"] - segments[0]["start"])
    wpm = round(total_words / (total_dur / 60.0), 1)
    beat_types = [b["beat"] for b in beats]
    full_text = " ".join(s["text"] for s in segments)
    keywords = _extract_keywords(full_text)

    alerts: list[str] = []
    if WEAK_HOOK_RE.search(segments[0]["text"]):
        alerts.append("WEAK_HOOK: Opening starts with a slow greeting ('Hi/Hello/Welcome') — jump straight into the problem, result, or bold hook in 0-3s.")
    if "cta" not in beat_types:
        alerts.append("MISSING_CTA: No clear call-to-action detected at the end (e.g., Order, Call, Visit, Follow, Link in bio).")
    if wpm > 190:
        alerts.append(f"FAST_PACE ({wpm} WPM): Consider tighter pauses or short 2-3 word 'bold_creator' captions.")
    elif wpm < 105:
        alerts.append(f"SLOW_PACE ({wpm} WPM): Tighten dead pauses with auto-editor / silence trim.")
    if len(fillers_found) >= 3:
        alerts.append(f"FILLERS_FOUND ({len(fillers_found)}): Review/trim filler words ({', '.join(sorted({f['word'].lower() for f in fillers_found}))}).")

    rec_plan = (content_intel or {}).get("recommended_plan", {
        "caption_style": "editorial_frameless",
        "transition": "dissolve",
        "motion_style": "editorial_doc",
        "lut": "neutral_film_balance.cube",
        "voice_preset": "natural",
        "duck_preset": "balanced",
        "music_gap_db": 18,
        "target_lufs": -14,
    })

    plan = {
        "video_type": (content_intel or {}).get("video_type", "unknown"),
        "content_type": (content_intel or {}).get("content_type", "educational_explainer"),
        "duration_sec": round(total_dur, 2),
        "total_words": total_words,
        "speaking_wpm": wpm,
        "keywords": keywords,
        "extracted_real_numbers": sorted(set(real_numbers))[:12],
        "recommended_plan": rec_plan,
        "alerts": alerts,
        "filler_hits": fillers_found[:30],
        "beats": beats,
        "element_cues": element_cues[:20],
    }

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "edit_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        md = [
            "# Auto-Director Edit Plan",
            f"- **Video Type:** `{plan['video_type']}` · **Content Type:** `{plan['content_type']}`",
            f"- **Duration:** `{plan['duration_sec']}s` · **Words:** `{total_words}` · **Pace:** `{wpm} WPM`",
            f"- **Recommended:** Captions `{rec_plan['caption_style']}` · Transition `{rec_plan['transition']}` · Motion `{rec_plan['motion_style']}` · LUT `{rec_plan['lut']}`",
            f"- **Audio Mix:** Voice `{rec_plan['voice_preset']}` · Duck `{rec_plan['duck_preset']}` · Music Gap `-{rec_plan['music_gap_db']} dB` · Target `{rec_plan['target_lufs']} LUFS`",
            f"- **Power Keywords:** {', '.join(f'`{k}`' for k in keywords) or '(none)'}",
            "",
            "## Retention & Script Alerts",
        ] + ([f"- {a}" for a in alerts] or ["- All script pacing & structure checks passed!"]) + [
            "",
            "## Beat Map",
            "| Time | Beat | Text | Matched B-Roll |",
            "| --- | --- | --- | --- |",
        ] + [
            f"| {b['start']:.1f}–{b['end']:.1f}s | `{b['beat']}` | {b['text'][:80].replace('|', '/')} | {', '.join(b['matched_broll']) or '-'} |"
            for b in beats
        ]
        (out_dir / "EDIT_PLAN.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        print(f"SCRIPT_PLAN_OK: {len(beats)} beats, {wpm} WPM, {len(alerts)} alert(s) -> {out_dir / 'EDIT_PLAN.md'}")
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Built-in free script & narrative beat analyzer (zero AI tokens).")
    ap.add_argument("target", nargs="?", default="", help="Project name, '<client>/<project>', or full folder path")
    ap.add_argument("--client", default="")
    ap.add_argument("--transcript", default="", help="Explicit transcript.json path")
    ap.add_argument("--script", default="", help="Explicit script.txt path")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()

    content_intel = None
    assets_dir = None
    out_dir = Path(args.out_dir) if args.out_dir else None
    tpath = Path(args.transcript) if args.transcript else None
    spath = Path(args.script) if args.script else None

    if args.target:
        proj = resolve_project(args.target, client=args.client or None, must_exist=False)
        out_dir = out_dir or proj.analysis_dir
        assets_dir = proj.assets_dir
        ci_p = proj.analysis_dir / "content_intel.json"
        if ci_p.exists():
            content_intel = json.loads(ci_p.read_text(encoding="utf-8"))
        if not tpath and (proj.analysis_dir / "transcript.json").exists():
            tpath = proj.analysis_dir / "transcript.json"
        if not spath and (proj.raw_dir / "script.txt").exists():
            spath = proj.raw_dir / "script.txt"

    if tpath and tpath.exists():
        segs = _load_segments_from_transcript(tpath)
    elif spath and spath.exists():
        segs = _load_segments_from_script(spath.read_text(encoding="utf-8-sig"))
    else:
        print("ERROR: Provide --transcript transcript.json, --script script.txt, or a project containing either.", file=sys.stderr)
        sys.exit(1)

    analyze_script(segs, content_intel=content_intel, assets_dir=assets_dir, out_dir=out_dir)


if __name__ == "__main__":
    main()
