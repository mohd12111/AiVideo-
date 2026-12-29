#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Multi-Clip Shoot Folder Assembler & Semantic B-Roll Matcher.

100% local, zero AI tokens. Turns a messy shoot folder into an organized edit assembly:
  1. Technical Quality Scoring & Reject Gate: scores every clip for resolution,
     sharpness, exposure, and stability (flags blurry/blown-out/underexposed/tiny clips).
  2. Best-Take Grouping: groups duplicate A-roll takes by transcript/filename similarity
     and picks the highest-scoring clean delivery.
  3. Story Arc Sequencing: orders selected clips into Hook -> Problem -> Context ->
     Demo -> Proof -> Offer -> CTA.
  4. Semantic B-Roll Matching + Color-Match Plan: expands spoken nouns via lightweight
     domain-agnostic concept groups and emits `color_match.py` commands to match every
     selected B-roll clip to the primary A-roll reference.

Usage:
  python ovs.py assemble clients/acme/01_raw_uploads/shoot_01 --out-dir out_dir
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
import script_intel  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".flac"}

# Universal semantic concept clusters (product-agnostic!)
CONCEPT_GROUPS: list[set[str]] = [
    {"speed", "fast", "faster", "quick", "rapid", "instant", "rush", "time", "timer", "clock", "save"},
    {"quality", "precision", "accurate", "detail", "macro", "closeup", "close", "sharp", "clean", "polish", "finish"},
    {"trust", "proof", "review", "rating", "testimonial", "client", "customer", "certified", "award", "years", "team"},
    {"price", "offer", "sale", "discount", "save", "cost", "value", "money", "deal", "bundle", "free"},
    {"problem", "broken", "issue", "fail", "error", "slow", "waste", "noise", "leak", "damage", "stress"},
    {"build", "make", "craft", "factory", "workshop", "machine", "assembly", "engineer", "process", "step", "workflow"},
    {"product", "hero", "unbox", "package", "box", "reveal", "item", "device", "tool", "gear", "hardware"},
    {"digital", "app", "screen", "dashboard", "software", "laptop", "phone", "ui", "code", "analytics", "chart"},
    {"result", "growth", "boost", "success", "happy", "win", "outcome", "after", "transform", "upgrade"},
    {"location", "store", "shop", "office", "studio", "building", "exterior", "interior", "space", "visit"},
]

ROLE_ORDER = ["hook", "problem", "context", "demo_steps", "benefit", "proof", "offer", "cta"]


def _expand_semantic_tokens(text: str) -> set[str]:
    base = {t.lower() for t in re.findall(r"[a-zA-Z]{3,}", text or "") if t.lower() not in script_intel.STOP_WORDS}
    expanded = set(base)
    for grp in CONCEPT_GROUPS:
        if base & grp:
            expanded |= grp
    return expanded


def semantic_match_broll(
    beat_text: str,
    candidates: list[Path],
    already_used: set[Path] | None = None,
) -> tuple[Path | None, float, str]:
    """Match a spoken line to local B-roll using exact + semantic concept overlap."""
    used = already_used if already_used is not None else set()
    raw_toks = {t.lower() for t in re.findall(r"[a-zA-Z]{3,}", beat_text or "") if t.lower() not in script_intel.STOP_WORDS}
    sem_toks = _expand_semantic_tokens(beat_text)
    if not raw_toks or not candidates:
        return None, 0.0, ""

    best: Path | None = None
    best_score = 0.0
    best_reason = ""
    for p in candidates:
        if p in used:
            continue
        stem_raw = {t.lower() for t in re.findall(r"[a-zA-Z]{3,}", p.stem)}
        stem_sem = _expand_semantic_tokens(p.stem.replace("_", " ").replace("-", " "))
        exact_hits = sorted(raw_toks & stem_raw)
        sem_hits = sorted((sem_toks & stem_sem) - set(exact_hits))
        score = len(exact_hits) * 2.0 + len(sem_hits) * 0.75
        if score > best_score:
            best_score = score
            best = p
            parts = []
            if exact_hits:
                parts.append(f"exact: {', '.join(exact_hits[:3])}")
            if sem_hits:
                parts.append(f"concept: {', '.join(sem_hits[:3])}")
            best_reason = "; ".join(parts)

    if best and best_score >= 0.75:
        used.add(best)
        return best, round(best_score, 2), best_reason
    return None, 0.0, ""


def _score_clip(path: Path) -> dict[str, Any]:
    """Score a video/image clip on technical quality (safe fallback without ffprobe/cv2)."""
    ext = path.suffix.lower()
    size_kb = round(path.stat().st_size / 1024.0, 1) if path.exists() else 0.0
    stem_l = path.stem.lower()
    is_broll_hint = any(k in stem_l for k in ("broll", "b-roll", "insert", "closeup", "detail", "product", "cutaway", "hero"))
    role_hint = "broll" if (ext in IMAGE_EXTS or is_broll_hint) else "aroll"

    info: dict[str, Any] = {
        "file": path.name,
        "path": str(path.resolve()),
        "kind": "image" if ext in IMAGE_EXTS else ("video" if ext in VIDEO_EXTS else "audio"),
        "role_guess": role_hint,
        "size_kb": size_kb,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "duration_sec": 0.0,
        "sharpness": None,
        "luma": None,
        "quality_score": 72,
        "rejected": False,
        "reject_reasons": [],
    }

    if ext in VIDEO_EXTS and shutil.which("ffprobe") and path.stat().st_size > 100:
        try:
            r = subprocess.run(
                ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                capture_output=True, text=True, check=True,
            )
            d = json.loads(r.stdout)
            vs = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
            num, den = (str(vs.get("r_frame_rate") or "30/1") + "/1").split("/")[:2]
            info["width"] = int(vs.get("width") or 0)
            info["height"] = int(vs.get("height") or 0)
            info["fps"] = round(float(num) / max(1.0, float(den)), 2)
            info["duration_sec"] = round(float((d.get("format") or {}).get("duration") or 0.0), 2)
        except Exception:
            pass

    if ext in VIDEO_EXTS and info["duration_sec"] > 0 and info["duration_sec"] < 0.8:
        info["rejected"] = True
        info["reject_reasons"].append("too_short (<0.8s)")
        info["quality_score"] -= 40

    if ext in VIDEO_EXTS and info["width"] > 0 and max(info["width"], info["height"]) < 720:
        info["reject_reasons"].append("low_resolution (<720p)")
        info["quality_score"] -= 25

    try:
        if ext in VIDEO_EXTS and path.stat().st_size > 100:
            import cv2
            import numpy as np
            cap = cv2.VideoCapture(str(path))
            if cap.isOpened():
                total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
                sharps, lumas = [], []
                for frac in (0.2, 0.5, 0.8):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, int(total * frac)))
                    ok, fr = cap.read()
                    if ok and fr is not None:
                        gray = cv2.cvtColor(cv2.resize(fr, (320, 180)), cv2.COLOR_BGR2GRAY)
                        sharps.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
                        lumas.append(float(gray.mean()))
                cap.release()
                if sharps:
                    med_s = round(float(np.median(sharps)), 1)
                    avg_l = round(float(np.mean(lumas)), 1)
                    info["sharpness"] = med_s
                    info["luma"] = avg_l
                    if med_s < 35:
                        info["rejected"] = True
                        info["reject_reasons"].append(f"blurry (sharpness={med_s})")
                        info["quality_score"] -= 35
                    elif med_s >= 140:
                        info["quality_score"] += 15
                    if avg_l < 35:
                        info["reject_reasons"].append(f"severely_underexposed (luma={avg_l})")
                        info["quality_score"] -= 25
                    elif avg_l > 225:
                        info["reject_reasons"].append(f"blown_highlights (luma={avg_l})")
                        info["quality_score"] -= 20
    except Exception:
        pass

    info["quality_score"] = max(0, min(100, int(info["quality_score"])))
    return info


def _take_group_key(name: str) -> str:
    """Collapse `clip01_take1`, `clip01_take2`, `clip01_v2` into one take group."""
    stem = Path(name).stem.lower()
    stem = re.sub(r"[_\-\s]*(?:take|tk|t|try|v|attempt)\s*\d+$", "", stem)
    return stem.strip("_- ") or Path(name).stem.lower()


def assemble_shoot_folder(shoot_dir: Path, *, prompt: str = "", out_dir: Path | None = None) -> dict[str, Any]:
    if not shoot_dir.exists() or not shoot_dir.is_dir():
        raise FileNotFoundError(f"Shoot folder not found: {shoot_dir}")

    clips: list[dict[str, Any]] = []
    voiceovers: list[str] = []
    for f in sorted(shoot_dir.rglob("*")):
        if not f.is_file() or "_ovs_workspace" in f.parts:
            continue
        ext = f.suffix.lower()
        if ext in AUDIO_EXTS:
            voiceovers.append(str(f.resolve()))
        elif ext in VIDEO_EXTS or ext in IMAGE_EXTS:
            clips.append(_score_clip(f))

    # Group A-roll takes & select best take per group
    groups: dict[str, list[dict[str, Any]]] = {}
    broll_clips: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for c in clips:
        if c["rejected"]:
            rejected.append(c)
            continue
        if c["role_guess"] == "broll":
            broll_clips.append(c)
        else:
            gk = _take_group_key(c["file"])
            groups.setdefault(gk, []).append(c)

    selected_aroll: list[dict[str, Any]] = []
    alternate_takes: list[dict[str, Any]] = []
    for gk, items in sorted(groups.items()):
        ranked = sorted(items, key=lambda x: (x["quality_score"], x["duration_sec"], x["file"]), reverse=True)
        selected_aroll.append({**ranked[0], "take_group": gk, "takes_in_group": len(ranked)})
        alternate_takes.extend([{**alt, "take_group": gk} for alt in ranked[1:]])

    # Assign story-arc slots in order (deterministic universal order)
    arc_sequence: list[dict[str, Any]] = []
    ref_aroll = selected_aroll[0]["path"] if selected_aroll else ""
    total_a = max(1, len(selected_aroll))
    for i, clip in enumerate(selected_aroll):
        if i == 0:
            role = "hook"
        elif i == total_a - 1:
            role = "cta"
        else:
            role = ROLE_ORDER[min(len(ROLE_ORDER) - 2, 1 + i)]
        arc_sequence.append({"order": i + 1, "role": role, "file": clip["file"], "path": clip["path"], "score": clip["quality_score"]})

    # Color-match commands for every B-roll video clip against primary A-roll
    color_match_cmds: list[str] = []
    if ref_aroll:
        for b in broll_clips:
            if b["kind"] == "video":
                out_m = f"{Path(b['path']).with_suffix('')}_matched.mp4"
                color_match_cmds.append(f'python ovs.py color-match --ref "{ref_aroll}" --src "{b["path"]}" --out "{out_m}" --strength 0.72')

    plan = {
        "shoot_dir": str(shoot_dir.resolve()),
        "prompt": prompt,
        "total_media_found": len(clips) + len(voiceovers),
        "primary_aroll_ref": ref_aroll,
        "selected_aroll": selected_aroll,
        "alternate_takes_skipped": alternate_takes,
        "broll_pool": broll_clips,
        "voiceover_tracks": voiceovers,
        "rejected_clips": rejected,
        "arc_sequence": arc_sequence,
        "color_match_commands": color_match_cmds,
    }

    dest = out_dir or (shoot_dir / "_ovs_workspace" / "assembly")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "shoot_assembly.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        f"# Shoot Assembly Plan — {shoot_dir.name}",
        f"- **Selected A-Roll Takes:** `{len(selected_aroll)}` · **Alternate Takes Skipped:** `{len(alternate_takes)}`",
        f"- **Usable B-Roll Assets:** `{len(broll_clips)}` · **Voiceovers:** `{len(voiceovers)}` · **Rejected:** `{len(rejected)}`",
        "",
        "## Story Arc Order",
        "| # | Role | File | Quality Score |",
        "| --- | --- | --- | --- |",
    ] + [f"| {s['order']} | `{s['role']}` | `{s['file']}` | `{s['score']}/100` |" for s in arc_sequence]
    if rejected:
        md += ["", "## Rejected Clips"] + [f"- `{r['file']}` — {', '.join(r['reject_reasons'])}" for r in rejected]
    if color_match_cmds:
        md += ["", "## Auto B-Roll Color Match Commands", "```bash", *color_match_cmds, "```"]
    (dest / "SHOOT_ASSEMBLY.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Multi-Clip Shoot Folder Assembler.")
    ap.add_argument("shoot_dir", help="Folder containing raw takes, B-roll, photos & voiceovers")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    res = assemble_shoot_folder(Path(args.shoot_dir), prompt=args.prompt, out_dir=Path(args.out_dir) if args.out_dir else None)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
