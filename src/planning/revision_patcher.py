#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Timestamped Revision Patcher.

100% local, zero AI tokens. Turns plain client review notes like:
  "at 0:14 calm the zoom, swap broll to hero_product.png, shorter endcard"
into a surgical patch on ONLY the matching beat/settings inside `pre_edit_plan.json`,
snapshots the previous plan into `plan_history/`, bumps `plan_version`, logs the
revision note, and records preference changes into Taste Memory!

Usage:
  python ovs.py revise --plan <pre_edit_plan.json> --note "at 0:08 calm the zoom and use dissolve"
  python ovs.py revise --plan <pre_edit_plan.json> --note "at 0:05 caption glass_pill, shorten endcard to 2s" --approve
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "planning"))
sys.path.insert(0, str(ROOT / "src" / "qc"))

import edit_planner  # noqa: E402
import taste_memory  # noqa: E402

TIME_RE = re.compile(r"\b(?:at\s+)?(?:(\d+):(\d{1,2})|(\d+(?:\.\d+)?)\s*s(?:ec)?)\b", re.I)
BEAT_ID_RE = re.compile(r"\b(B\d{2})\b", re.I)
BROLL_RE = re.compile(r"\b(?:broll|b-roll|swap\s+broll\s+to|use\s+clip)\s+([\w.\-/]+\.(?:mp4|mov|mkv|webm|jpg|jpeg|png|webp))\b", re.I)
ENDCARD_RE = re.compile(r"\bendcard\s+(?:to\s+)?(\d+(?:\.\d+)?)\s*s?\b", re.I)
CAPTION_STYLES = (
    "hormozi_pop", "beast_bold", "reel_bounce", "karaoke_highlight", "stacked_punch",
    "bold_creator", "glass_pill", "editorial_frameless", "two_tone_editorial",
    "outline_ghost", "neon_glow", "cinema_subtitle", "typewriter_doc", "minimal_mono", "split_accent",
)
TX_STYLES = (
    "hard_cut", "dissolve", "luma_fade", "film_burn", "whip_left", "whip_right",
    "zoom_in", "circle_open", "slide_left", "slide_right", "none",
)


def parse_timestamp(note: str) -> float | None:
    m = TIME_RE.search(note or "")
    if not m:
        return None
    if m.group(1) is not None:
        return int(m.group(1)) * 60.0 + int(m.group(2))
    return float(m.group(3))


def find_target_beat(storyboard: list[dict[str, Any]], note: str) -> dict[str, Any] | None:
    bm = BEAT_ID_RE.search(note or "")
    if bm:
        bid = bm.group(1).upper()
        hit = next((b for b in storyboard if str(b.get("id", "")).upper() == bid), None)
        if hit:
            return hit
    ts = parse_timestamp(note)
    if ts is not None:
        for b in storyboard:
            if float(b["start"]) <= ts <= float(b["end"]):
                return b
        if storyboard:
            return min(storyboard, key=lambda b: abs(float(b["start"]) - ts))
    return None


def apply_revision_note(
    plan: dict[str, Any],
    note: str,
    *,
    approve: bool = False,
    learn_taste: bool = True,
) -> dict[str, Any]:
    """Apply a surgical note-driven patch to `plan` and return a structured diff summary."""
    before = copy.deepcopy(plan)
    nl = (note or "").lower()
    sb = plan.get("storyboard") or []
    st = plan.setdefault("settings", {})
    changes: list[str] = []

    target = find_target_beat(sb, note)
    scope_label = f"{target['id']} ({target['start']:.1f}-{target['end']:.1f}s)" if target else "global"

    # Camera calmness / zoom adjustments
    if any(k in nl for k in ("calm", "still", "tripod", "no zoom", "less zoom", "stop zoom", "steady")):
        if target:
            target.setdefault("camera", {})["style"] = "calm_tripod"
            target["camera"]["zoom_to"] = 1.0
            target["camera"]["drift_x"] = 0
            changes.append(f"{target['id']}: camera -> calm_tripod (zoom=1.0)")
        else:
            st.setdefault("camera_and_focus", {})["default_style"] = "calm_tripod"
            for b in sb:
                b.setdefault("camera", {})["style"] = "calm_tripod"
                b["camera"]["zoom_to"] = 1.0
            changes.append("global: camera -> calm_tripod")
    elif "punch zoom" in nl or "tighter zoom" in nl:
        if target:
            target.setdefault("camera", {})["style"] = "punch_zoom"
            target["camera"]["zoom_to"] = 1.08
            changes.append(f"{target['id']}: camera -> punch_zoom")

    # Explicit transition change
    for txs in TX_STYLES:
        if txs.replace("_", " ") in nl or txs in nl:
            opt = "none" if txs in ("none", "hard_cut") else ("vignette_dip" if txs in ("dissolve", "luma_fade") else ("leak" if txs == "film_burn" else "sweep"))
            if target:
                target.setdefault("transition_in", {})["xfade"] = txs
                target["transition_in"]["optical_kind"] = opt
                changes.append(f"{target['id']}: transition -> {txs}")
            else:
                st.setdefault("transitions", {})["default_style"] = txs
                changes.append(f"global: transition -> {txs}")
            break

    # Explicit caption style change
    for cs in CAPTION_STYLES:
        if cs.replace("_", " ") in nl or cs in nl:
            if target:
                target.setdefault("captions", {})["style"] = cs
                changes.append(f"{target['id']}: caption -> {cs}")
            else:
                st.setdefault("captions", {})["style"] = cs
                for b in sb:
                    b.setdefault("captions", {})["style"] = cs
                changes.append(f"global: caption -> {cs}")
            break

    # Remove B-roll or swap B-roll filename
    if any(k in nl for k in ("remove broll", "no broll", "drop broll", "remove b-roll", "no b-roll")):
        if target:
            target.setdefault("broll", {})["enabled"] = False
            target["broll"]["layout"] = "none"
            changes.append(f"{target['id']}: broll disabled")
        else:
            st.setdefault("broll", {})["enabled"] = False
            changes.append("global: broll disabled")
    else:
        bm = BROLL_RE.search(note or "")
        if bm and target:
            new_name = Path(bm.group(1)).name
            target.setdefault("broll", {})["asset_name"] = new_name
            target["broll"]["asset_path"] = bm.group(1)
            target["broll"]["enabled"] = True
            target["broll"]["match_reason"] = f"manual revision note: {note[:60]}"
            changes.append(f"{target['id']}: broll -> {new_name}")

    # Endcard adjustments
    if any(k in nl for k in ("no endcard", "remove endcard", "drop endcard")):
        st.setdefault("pacing_and_export", {})["endcard_sec"] = 0.0
        st.setdefault("animations", {})["endcard"] = False
        changes.append("global: endcard removed")
    else:
        em = ENDCARD_RE.search(note or "")
        if em:
            sec = max(0.0, float(em.group(1)))
            st.setdefault("pacing_and_export", {})["endcard_sec"] = sec
            st.setdefault("animations", {})["endcard"] = sec >= 1.0
            changes.append(f"global: endcard -> {sec}s")

    # Quiet / subtler music or louder voice
    if any(k in nl for k in ("quieter music", "lower music", "music down", "more voice")):
        aud = st.setdefault("audio", {})
        aud["music_gap_db"] = min(28, int(aud.get("music_gap_db") or 18) + 3)
        changes.append(f"global: music_gap_db -> -{aud['music_gap_db']} dB")

    # Bump version & record revision history
    plan["plan_version"] = int(plan.get("plan_version") or 1) + 1
    plan["updated_at"] = time.strftime("%Y-%m-%d %H:%M")
    if approve:
        plan["status"] = "approved"
        plan["approved_at"] = plan["updated_at"]
    plan.setdefault("revision_log", []).append({
        "version": plan["plan_version"],
        "at": plan["updated_at"],
        "scope": scope_label,
        "note": note,
        "changes": changes,
    })
    plan["edl_preview"] = edit_planner._build_edl_preview(plan)

    taste_res = None
    if learn_taste and changes:
        client = str(plan.get("client") or "default_client")
        if client != "external":
            taste_res = taste_memory.record_taste_from_diff(client, before, plan)

    return {
        "plan_version": plan["plan_version"],
        "scope": scope_label,
        "note": note,
        "changes": changes,
        "taste_updated": bool(taste_res and taste_res.get("changes")),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Timestamped Revision Patcher.")
    ap.add_argument("--plan", required=True, help="Path to pre_edit_plan.json")
    ap.add_argument("--note", required=True, help="Revision note, e.g. 'at 0:08 calm the zoom and use dissolve'")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--no-taste", action="store_true")
    ap.add_argument("--no-frames", action="store_true")
    args = ap.parse_args()

    pp = Path(args.plan).resolve()
    plan = edit_planner.load_plan(pp)
    # Snapshot before patching
    hist_dir = pp.parent / "plan_history"
    hist_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(pp), str(hist_dir / f"pre_edit_plan_v{plan.get('plan_version', 1)}_{int(time.time())}.json"))

    res = apply_revision_note(plan, args.note, approve=args.approve, learn_taste=not args.no_taste)
    edit_planner.write_plan_artifacts(plan, pp.parent, render_frames=not args.no_frames)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
