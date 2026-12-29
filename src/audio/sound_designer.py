#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Layered Sound Design Planner.

100% local, zero AI tokens. Upgrades audio from "voice + looping music + whoosh"
to a human-mixed acoustic bed:
  1. Room tone / subtle ambience bed (`-42 dBFS`) under cuts so silence never
     feels artificially dead.
  2. Micro-SFX tied to motion & graphic elements (card tick, stat pop, B-roll
     swipe, hook sub-drop, riser leading into proof/offer/CTA).
  3. Downbeat-aligned music ending: snaps target music fade/resolve onto the
     nearest 4/4 bar boundary for the detected or configured BPM.
  4. Sentence-level ducking envelope keyframes (natural attack/release ramps).

Usage:
  python ovs.py sound-plan --plan <pre_edit_plan.json> [--bpm 112] --out sound_plan.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def snap_music_end_to_bar(total_dur: float, bpm: float = 110.0, beats_per_bar: int = 4) -> dict[str, Any]:
    """Find the musical bar boundary closest to `total_dur` so music resolves cleanly."""
    bpm_clean = max(60.0, min(200.0, float(bpm or 110.0)))
    bar_sec = (60.0 / bpm_clean) * beats_per_bar
    n_bars = max(1, int(round(total_dur / bar_sec)))
    snapped = round(n_bars * bar_sec, 2)
    # Prefer slight tail or tighten within +/- 1.4s so the final hit lands right on the CTA
    if snapped < total_dur - 1.5:
        n_bars += 1
        snapped = round(n_bars * bar_sec, 2)
    return {
        "bpm": round(bpm_clean, 1),
        "bar_duration_sec": round(bar_sec, 3),
        "bars": n_bars,
        "target_duration_sec": round(total_dur, 2),
        "snapped_end_sec": snapped,
        "delta_sec": round(snapped - total_dur, 2),
        "fade_out_sec": round(min(2.2, max(0.8, bar_sec * 0.75)), 2),
    }


def build_ducking_envelope(
    storyboard: list[dict[str, Any]],
    total_dur: float,
    *,
    music_gap_db: float = 18.0,
    endcard_sec: float = 3.2,
) -> list[dict[str, Any]]:
    """Build smooth sentence-level music ducking keyframes (dB relative to unity)."""
    speech_level = round(-max(10.0, min(28.0, float(music_gap_db))), 1)
    open_level = round(speech_level + 7.0, 1)
    env: list[dict[str, Any]] = []
    for b in storyboard:
        st = float(b.get("start") or 0.0)
        en = float(b.get("end") or st + 2.0)
        has_speech = bool(str(b.get("spoken_text") or "").strip())
        target = speech_level if has_speech else open_level
        env.append({
            "beat_id": b.get("id", ""),
            "start": round(st, 2),
            "end": round(en, 2),
            "target_db": target,
            "attack_ms": 180 if has_speech else 320,
            "release_ms": 420,
        })
    if endcard_sec >= 0.8:
        vid_end = max(0.0, total_dur - endcard_sec)
        env.append({
            "beat_id": "ENDCARD",
            "start": round(vid_end, 2),
            "end": round(total_dur, 2),
            "target_db": round(speech_level + 8.5, 1),
            "attack_ms": 380,
            "release_ms": 600,
        })
    return env


def build_sound_design_plan(
    plan: dict[str, Any],
    *,
    bpm: float = 110.0,
) -> dict[str, Any]:
    und = plan.get("understanding") or {}
    st = plan.get("settings") or {}
    aud = st.get("audio") or {}
    exp = st.get("pacing_and_export") or {}
    sb = plan.get("storyboard") or []

    vid_dur = float(und.get("duration_sec") or 0.0)
    endcard_sec = float(exp.get("endcard_sec") or 0.0)
    total_dur = round(vid_dur + endcard_sec, 2)
    music_gap = float(aud.get("music_gap_db") or 18.0)

    cues: list[dict[str, Any]] = []
    if sb:
        cues.append({
            "at_sec": 0.04,
            "layer": "sub_hit",
            "cue": "hook_sub_drop",
            "gain_db": -16.0,
            "reason": "Opening scroll-stop bass accent on frame 1.",
        })
    for i, b in enumerate(sb):
        bst = float(b.get("start") or 0.0)
        elements = list((b.get("animation") or {}).get("elements") or [])
        role = str(b.get("role") or "")
        if i > 0:
            opt = str((b.get("transition_in") or {}).get("optical_kind") or "none")
            if opt != "none":
                cues.append({
                    "at_sec": round(max(0.0, bst - 0.14), 2),
                    "layer": "transition",
                    "cue": f"whoosh_{opt}",
                    "gain_db": -22.0,
                    "reason": f"Matched to {b.get('id')} incoming transition ({opt}).",
                })
        if "stat_counter" in elements:
            cues.append({"at_sec": round(bst + 0.25, 2), "layer": "micro_sfx", "cue": "crisp_pop_tick", "gain_db": -24.0, "reason": "Subtle numeric stat pop."})
        elif "chapter_pill" in elements and i > 0:
            cues.append({"at_sec": round(bst + 0.20, 2), "layer": "micro_sfx", "cue": "soft_ui_click", "gain_db": -27.0, "reason": "Light tactile cue on chapter pill entrance."})
        if "broll_overlay" in elements:
            cues.append({"at_sec": round(bst + 0.10, 2), "layer": "micro_sfx", "cue": "paper_swipe_soft", "gain_db": -25.0, "reason": "Organic texture under B-roll entrance."})
        if role in ("proof", "offer", "cta") and bst >= 1.2:
            cues.append({"at_sec": round(max(0.0, bst - 1.0), 2), "layer": "riser", "cue": "soft_air_riser", "gain_db": -23.0, "reason": f"Builds subtle anticipation into {role.upper()}."})

    cues.sort(key=lambda c: c["at_sec"])
    return {
        "total_duration_sec": total_dur,
        "target_lufs": float(aud.get("target_lufs") or -14.0),
        "true_peak_dbtp": -1.5,
        "room_tone_bed": {
            "enabled": True,
            "level_dbfs": -42.0,
            "purpose": "Eliminates dead-silence drops across tight filler & retake cuts.",
        },
        "music_bar_sync": snap_music_end_to_bar(total_dur, bpm=bpm),
        "ducking_envelope": build_ducking_envelope(sb, total_dur, music_gap_db=music_gap, endcard_sec=endcard_sec),
        "sfx_cue_count": len(cues),
        "sfx_cues": cues,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Layered Sound Design Planner.")
    ap.add_argument("--plan", required=True, help="Path to pre_edit_plan.json")
    ap.add_argument("--bpm", type=float, default=110.0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    res = build_sound_design_plan(plan, bpm=args.bpm)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
