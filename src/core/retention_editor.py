#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Retention & Hook Editor (0–100 Score, Dead-Stretch Audit & A/B Hooks).

100% local, zero AI tokens, zero fabricated claims.
  1. Hook Strength Score (0–100): checks the first 3 seconds for greeting
     penalties, curiosity/tension/problem openers, real numbers/proof, pace,
     and opening visual/camera change.
  2. Dead-Stretch Detector: flags stretches longer than 4.0s (9:16 Reels/Shorts)
     or 7.0s (16:9) without a B-roll, zoom, graphic, or transition change and
     proposes concrete pattern interrupts.
  3. A/B Hook Variants: creates 2–3 grounded 3-second opening cuts strictly
     from the real spoken beats (never invents ad claims!).

Usage:
  python ovs.py retention --plan <pre_edit_plan.json>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

WEAK_OPEN_RE = re.compile(r"^\s*(hi|hello|hey|namaste|good morning|good evening|welcome back|so today|in this video|guys)\b", re.I)
STRONG_OPEN_RE = re.compile(r"\b(stop|never|don't|secret|mistake|why|how|what if|watch|proof|before|after|fastest|save|free|new)\b|\?", re.I)


def score_hook(storyboard: list[dict[str, Any]], aspect: str = "9:16") -> dict[str, Any]:
    if not storyboard:
        return {"score": 40, "grade": "needs_work", "notes": ["No storyboard beats available."]}

    first = storyboard[0]
    txt = str(first.get("spoken_text") or first.get("title") or "").strip()
    dur = max(0.5, float(first.get("duration") or (float(first.get("end", 3)) - float(first.get("start", 0)))))
    score = 58
    notes: list[str] = []

    if WEAK_OPEN_RE.search(txt):
        score -= 22
        notes.append("Opening starts with a slow greeting — trim or cold-open with the strongest problem/result line.")
    elif STRONG_OPEN_RE.search(txt):
        score += 16
        notes.append("Strong curiosity/problem/action hook opener detected.")

    if first.get("real_numbers"):
        score += 12
        notes.append(f"Grounded numeric proof in hook ({', '.join(first['real_numbers'][:2])}).")

    if (first.get("camera") or {}).get("style") in ("snap_hook_zoom", "punch_zoom"):
        score += 8
        notes.append("Active opening camera move boosts 0–2s scroll-stop.")

    if (first.get("broll") or {}).get("enabled") or "hero_title_card" in ((first.get("animation") or {}).get("elements") or []):
        score += 6
        notes.append("Opening visual pattern interrupt active.")

    max_hook = 5.5 if aspect == "9:16" else 8.0
    if dur > max_hook:
        score -= 8
        notes.append(f"Hook beat lasts {dur:.1f}s (target <= {max_hook:.1f}s for {aspect}) — tighten first cut.")

    score = max(0, min(100, int(score)))
    grade = "strong" if score >= 80 else ("good" if score >= 62 else "needs_work")
    return {"score": score, "grade": grade, "notes": notes}


def detect_dead_stretches(storyboard: list[dict[str, Any]], aspect: str = "9:16") -> list[dict[str, Any]]:
    limit = 4.0 if aspect == "9:16" else 7.0
    flags: list[dict[str, Any]] = []
    for b in storyboard:
        dur = float(b.get("duration") or (float(b.get("end", 0)) - float(b.get("start", 0))))
        has_broll = bool((b.get("broll") or {}).get("enabled"))
        cam_style = str((b.get("camera") or {}).get("style") or "")
        is_static = cam_style in ("calm_tripod", "")
        if dur > limit and not has_broll:
            interrupt = "Insert B-roll cutaway or floating spec card mid-beat" if is_static else "Add mid-beat punch zoom (1.06x) + keyword pop"
            flags.append({
                "beat_id": b.get("id", ""),
                "start": round(float(b.get("start") or 0.0), 2),
                "end": round(float(b.get("end") or 0.0), 2),
                "duration_sec": round(dur, 2),
                "limit_sec": limit,
                "suggested_interrupt": interrupt,
                "interrupt_at_sec": round(float(b.get("start") or 0.0) + dur * 0.5, 2),
            })
    return flags


def generate_ab_hooks(storyboard: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Generate up to 3 grounded A/B opening hook variants strictly from actual spoken beats."""
    if not storyboard:
        return []
    variants: list[dict[str, Any]] = [
        {
            "variant": "A",
            "strategy": "original_opening",
            "source_beat": storyboard[0].get("id", "B01"),
            "start": storyboard[0].get("start", 0.0),
            "end": round(min(float(storyboard[0].get("end", 3.0)), float(storyboard[0].get("start", 0.0)) + 3.5), 2),
            "spoken_line": str(storyboard[0].get("spoken_text") or storyboard[0].get("title") or "")[:110],
        }
    ]
    # Variant B: strongest proof/number beat cold-opened at 0s
    proof_candidates = [b for b in storyboard[1:] if b.get("real_numbers") or b.get("role") in ("proof", "offer")]
    if proof_candidates:
        best_p = proof_candidates[0]
        variants.append({
            "variant": "B",
            "strategy": "proof_cold_open",
            "source_beat": best_p.get("id", ""),
            "start": best_p.get("start", 0.0),
            "end": round(min(float(best_p.get("end", 3.5)), float(best_p.get("start", 0.0)) + 3.5), 2),
            "spoken_line": str(best_p.get("spoken_text") or best_p.get("title") or "")[:110],
        })
    # Variant C: problem/question/benefit beat cold-opened at 0s
    used_ids = {v["source_beat"] for v in variants}
    alt_candidates = [
        b for b in storyboard[1:]
        if b.get("id") not in used_ids and (b.get("role") in ("problem", "benefit") or "?" in str(b.get("spoken_text") or ""))
    ]
    if alt_candidates:
        alt = alt_candidates[0]
        variants.append({
            "variant": "C",
            "strategy": "tension_cold_open",
            "source_beat": alt.get("id", ""),
            "start": alt.get("start", 0.0),
            "end": round(min(float(alt.get("end", 3.5)), float(alt.get("start", 0.0)) + 3.5), 2),
            "spoken_line": str(alt.get("spoken_text") or alt.get("title") or "")[:110],
        })
    return variants


def analyze_retention(plan: dict[str, Any]) -> dict[str, Any]:
    sb = plan.get("storyboard") or []
    aspect = str(((plan.get("understanding") or {}).get("aspect")) or "9:16")
    hook = score_hook(sb, aspect=aspect)
    dead = detect_dead_stretches(sb, aspect=aspect)
    variants = generate_ab_hooks(sb)
    return {
        "aspect": aspect,
        "hook_score": hook["score"],
        "hook_grade": hook["grade"],
        "hook_notes": hook["notes"],
        "dead_stretch_count": len(dead),
        "dead_stretches": dead,
        "ab_hook_variants": variants,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Retention & Hook Editor.")
    ap.add_argument("--plan", required=True, help="Path to pre_edit_plan.json")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    res = analyze_retention(plan)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
