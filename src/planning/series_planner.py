#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Batch / Series Planner (Brand Consistency + Feed Variety).

100% local, zero AI tokens. Plans a batch of 2–20 raw episodes in one command:
  - Keeps brand identity, LUT, LUFS, and learned Taste Memory consistent across
    the entire series.
  - Intentionally rotates subtle variation (hook framing, animation ease,
    opening transition rhythm, B-roll layout) so a creator's feed NEVER looks
    copy-pasted!
  - Outputs `SERIES_PLAN.json` + `SERIES_PLAN.md` plus each episode's own
    `pre_edit_plan.json` and `STORYBOARD.md`.

Usage:
  python ovs.py series-plan clients/acme/01_raw_uploads/batch_01 --prompt "Clean founder tips"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "planning"))
sys.path.insert(0, str(ROOT / "src" / "qc"))

import edit_planner  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
HOOK_CAMERA_ROTATION = ["snap_hook_zoom", "ken_burns_push", "calm_tripod", "punch_zoom"]
BROLL_LAYOUT_ROTATION = ["framed_card", "full_cutaway", "split_screen", "pip_card"]
ANIM_ROTATION = ["smooth_editorial", "slide_snap", "type_reveal", "minimal_fade"]


def plan_series(
    folder: Path,
    *,
    prompt: str = "",
    client: str = "",
    out_dir: Path | None = None,
    allow_transcribe: bool = False,
    render_frames: bool = False,
) -> dict[str, Any]:
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Series folder not found: {folder}")

    videos = sorted(
        f for f in folder.rglob("*")
        if f.is_file() and f.suffix.lower() in VIDEO_EXTS and "_ovs_workspace" not in f.parts
    )
    if not videos:
        raise FileNotFoundError(f"No video files found in {folder}")

    base_out = out_dir.resolve() if out_dir else (folder / "_ovs_workspace" / "series_plan")
    base_out.mkdir(parents=True, exist_ok=True)
    episodes: list[dict[str, Any]] = []

    for idx, vp in enumerate(videos):
        ep_slug = vp.stem
        ep_out = base_out / ep_slug
        cam_pick = HOOK_CAMERA_ROTATION[idx % len(HOOK_CAMERA_ROTATION)]
        broll_pick = BROLL_LAYOUT_ROTATION[idx % len(BROLL_LAYOUT_ROTATION)]
        anim_pick = ANIM_ROTATION[idx % len(ANIM_ROTATION)]
        plan = edit_planner.create_plan(
            vp,
            prompt=prompt,
            client=client,
            episode=ep_slug,
            camera_style=cam_pick,
            broll_layout=broll_pick,
            animation_preset=anim_pick,
            out_dir=ep_out,
            allow_transcribe=allow_transcribe,
            render_frames=render_frames,
        )
        episodes.append({
            "episode_index": idx + 1,
            "file": vp.name,
            "title": plan["title"],
            "plan_json": plan["artifacts"]["plan_json"],
            "storyboard_md": plan["artifacts"]["storyboard_md"],
            "camera_style": cam_pick,
            "broll_layout": broll_pick,
            "animation_preset": anim_pick,
            "caption_style": plan["settings"]["captions"]["style"],
            "human_realism_score": (plan.get("human_realism") or {}).get("human_realism_score"),
            "hook_score": (plan.get("retention") or {}).get("hook_score"),
        })

    manifest = {
        "series_folder": str(folder.resolve()),
        "episode_count": len(episodes),
        "prompt": prompt,
        "consistency_policy": "Shared brand palette, LUT, LUFS & Taste Memory; rotated hook camera, B-roll layout & animation ease.",
        "episodes": episodes,
    }
    (base_out / "SERIES_PLAN.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        f"# Series Batch Plan — {folder.name} ({len(episodes)} episodes)",
        f"- **Policy:** {manifest['consistency_policy']}",
        "",
        "| # | File | Caption Style | Hook Camera | B-Roll Layout | Anim Ease | Hook Score | Realism |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ] + [
        f"| {e['episode_index']} | `{e['file']}` | `{e['caption_style']}` | `{e['camera_style']}` | `{e['broll_layout']}` | `{e['animation_preset']}` | `{e['hook_score']}` | `{e['human_realism_score']}` |"
        for e in episodes
    ]
    (base_out / "SERIES_PLAN.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Batch / Series Planner.")
    ap.add_argument("folder", help="Folder containing multiple episode raw videos")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--client", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--transcribe", action="store_true")
    ap.add_argument("--frames", action="store_true")
    args = ap.parse_args()
    res = plan_series(
        Path(args.folder),
        prompt=args.prompt,
        client=args.client,
        out_dir=Path(args.out_dir) if args.out_dir else None,
        allow_transcribe=args.transcribe,
        render_frames=args.frames,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
