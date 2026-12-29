#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Multi-Aspect Reframe & A/B Hook Exporter.

100% local, zero AI tokens. Turns one approved master video + `pre_edit_plan.json`
into:
  - `9:16`, `1:1`, and `16:9` aspect-matched MP4 exports (using `tracking_and_reframe`)
  - Up to 3 playable 3.5s A/B opening hook MP4 clips (using `retention.ab_hook_variants`)
Supports `--dry-run` (default when FFmpeg missing) to inspect exact commands cleanly!

Usage:
  python ovs.py multi-export --video master.mp4 --plan <pre_edit_plan.json> --out-dir out/multi [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def build_export_jobs(
    master_video: Path,
    plan: dict[str, Any],
    out_dir: Path,
    *,
    aspects: list[str] | None = None,
    include_ab_hooks: bool = True,
) -> list[dict[str, Any]]:
    reframe = ((plan.get("tracking_and_reframe") or {}).get("reframe_plan")) or {}
    targets = aspects or list(reframe.keys()) or ["9:16", "1:1", "16:9"]
    stem = master_video.stem
    jobs: list[dict[str, Any]] = []

    for asp in targets:
        rf = reframe.get(asp) or {}
        crop = str(rf.get("ffmpeg_crop") or "")
        safe_asp = asp.replace(":", "x")
        out_f = out_dir / f"{stem}_{safe_asp}.mp4"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(master_video)]
        if crop and rf.get("crop_mode") != "native_no_crop":
            cmd += ["-vf", crop]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out_f)]
        jobs.append({"kind": "aspect", "label": asp, "output": str(out_f), "cmd": cmd})

    if include_ab_hooks:
        for v in ((plan.get("retention") or {}).get("ab_hook_variants")) or []:
            label = str(v.get("variant") or "A")
            st = float(v.get("start") or 0.0)
            en = max(st + 0.5, float(v.get("end") or st + 3.5))
            out_f = out_dir / f"{stem}_HOOK_{label}_{v.get('strategy', 'cut')}.mp4"
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{st:.2f}", "-to", f"{en:.2f}", "-i", str(master_video),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_f),
            ]
            jobs.append({"kind": "ab_hook", "label": label, "output": str(out_f), "cmd": cmd})
    return jobs


def run_multi_export(
    master_video: Path,
    plan: dict[str, Any],
    out_dir: Path,
    *,
    aspects: list[str] | None = None,
    include_ab_hooks: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = build_export_jobs(master_video, plan, out_dir, aspects=aspects, include_ab_hooks=include_ab_hooks)
    has_ff = bool(shutil.which("ffmpeg"))
    executed: list[dict[str, Any]] = []
    for j in jobs:
        if dry_run or not has_ff or not master_video.exists():
            executed.append({**j, "status": "planned"})
            continue
        r = subprocess.run(j["cmd"], check=False)
        executed.append({**j, "status": "ok" if r.returncode == 0 else f"error:{r.returncode}"})
    manifest = {"master": str(master_video), "ffmpeg_available": has_ff, "dry_run": dry_run or not has_ff, "jobs": executed}
    (out_dir / "MULTI_EXPORT_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Multi-Aspect & A/B Hook Exporter.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--aspects", default="")
    ap.add_argument("--no-hooks", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    asps = [a.strip() for a in args.aspects.split(",") if a.strip()] or None
    res = run_multi_export(Path(args.video), plan, Path(args.out_dir), aspects=asps, include_ab_hooks=not args.no_hooks, dry_run=args.dry_run)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
