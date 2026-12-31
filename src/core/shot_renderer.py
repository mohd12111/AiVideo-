#!/usr/bin/env python3
"""Open Video Studio — Clean-Room Per-Shot Cached Renderer & Alpha Overlay Exporter.

Original implementation (zero noncommercial third-party code):
- Content-hashed per-shot segment caching (change 1 shot -> re-render only that shot!)
- First-shot sample approval mode (--first-shot-sample) with trimmed audio preview
- Single-shot transparent overlay export (--alpha-shot s2 --alpha-fmt webm|mov)

Manifest JSON schema:
{
  "width": 1080, "height": 1920, "fps": 30,
  "audio": "path/to/voiceover.mp3",  // optional
  "shots": [
    {"id": "s1", "html": "page.html", "start": 0.0, "end": 4.2, "seek_fn": "window.seek"},
    {"id": "s2", "html": "page.html", "start": 4.2, "end": 9.0, "seek_fn": "window.seek"}
  ]
}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    shots = list(manifest.get("shots") or [])
    if not shots:
        raise ValueError("Manifest must contain a non-empty 'shots' list.")
    seen: set[str] = set()
    for s in shots:
        sid = str(s.get("id") or "").strip()
        if not sid or sid in seen:
            raise ValueError(f"Each shot must have a unique non-empty 'id' (bad id: {sid!r}).")
        seen.add(sid)
        start = float(s["start"])
        end = float(s["end"])
        if end <= start:
            raise ValueError(f"Shot '{sid}' must have end > start ({start} >= {end}).")
    return manifest


def compute_shot_hash(shot: dict[str, Any], html_bytes: bytes, width: int, height: int, fps: int) -> str:
    h = hashlib.sha256()
    h.update(html_bytes)
    meta = json.dumps({
        "id": shot["id"],
        "start": round(float(shot["start"]), 4),
        "end": round(float(shot["end"]), 4),
        "seek_fn": shot.get("seek_fn", "window.seek"),
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
    }, sort_keys=True)
    h.update(meta.encode("utf-8"))
    return h.hexdigest()[:16]


def select_shots_to_render(
    shots: list[dict[str, Any]],
    only_id: str | None = None,
    first_shot_sample: bool = False,
) -> list[dict[str, Any]]:
    if first_shot_sample:
        return [shots[0]]
    if only_id:
        matches = [s for s in shots if str(s["id"]) == only_id]
        if not matches:
            raise KeyError(f"Shot id '{only_id}' not found in manifest.")
        return matches
    return list(shots)


def build_concat_list(segment_paths: list[Path]) -> str:
    lines = []
    for p in segment_paths:
        escaped = str(p.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    return "\n".join(lines) + "\n"


def _render_segment(
    html_path: Path,
    out_path: Path,
    start: float,
    end: float,
    width: int,
    height: int,
    fps: int,
    seek_fn: str = "window.seek",
    alpha_fmt: str | None = None,
) -> None:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for shot-render. Install with: pip install playwright && playwright install chromium"
        ) from exc

    dur = max(0.05, end - start)
    n_frames = max(1, int(round(dur * fps)))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if alpha_fmt == "webm":
        vcodec_args = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24"]
        img_type = "png"
        omit_bg = True
    elif alpha_fmt == "mov":
        vcodec_args = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
        img_type = "png"
        omit_bg = True
    else:
        vcodec_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        img_type = "jpeg"
        omit_bg = False

    ff = subprocess.Popen([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
        *vcodec_args,
        str(out_path),
    ], stdin=subprocess.PIPE)
    assert ff.stdin is not None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.evaluate("document.fonts ? document.fonts.ready : Promise.resolve()")
            for idx in range(n_frames):
                t = start + idx / fps
                page.evaluate(f"if (typeof {seek_fn} === 'function') {seek_fn}({t:.4f});")
                if img_type == "png":
                    ff.stdin.write(page.screenshot(type="png", omit_background=omit_bg))
                else:
                    ff.stdin.write(page.screenshot(type="jpeg", quality=90))
            browser.close()
    finally:
        ff.stdin.close()
        ff.wait()

    if ff.returncode != 0:
        raise RuntimeError(f"FFmpeg failed encoding {out_path} (exit {ff.returncode})")


def run_shot_render(
    manifest_path: Path,
    cache_dir: Path,
    out_path: Path,
    only_id: str | None = None,
    first_shot_sample: bool = False,
    alpha_shot: str | None = None,
    alpha_fmt: str = "webm",
    force: bool = False,
) -> dict[str, Any]:
    manifest = validate_manifest(json.loads(manifest_path.read_text(encoding="utf-8")))
    base_dir = manifest_path.resolve().parent
    width = int(manifest.get("width", 1080))
    height = int(manifest.get("height", 1920))
    fps = int(manifest.get("fps", 30))
    audio_raw = manifest.get("audio")
    audio_path = (base_dir / audio_raw).resolve() if audio_raw else None
    shots: list[dict[str, Any]] = manifest["shots"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    if alpha_shot:
        target = select_shots_to_render(shots, only_id=alpha_shot)[0]
        html_p = (base_dir / target["html"]).resolve()
        _render_segment(
            html_p, out_path, float(target["start"]), float(target["end"]),
            width, height, fps, target.get("seek_fn", "window.seek"), alpha_fmt=alpha_fmt,
        )
        return {"mode": "alpha", "shot": alpha_shot, "output": str(out_path)}

    targets = select_shots_to_render(shots, only_id=only_id, first_shot_sample=first_shot_sample)
    target_ids = {s["id"] for s in targets}
    rendered: list[str] = []
    reused: list[str] = []
    segment_paths: list[Path] = []

    for s in shots:
        sid = str(s["id"])
        if first_shot_sample and sid not in target_ids:
            continue
        html_p = (base_dir / s["html"]).resolve()
        digest = compute_shot_hash(s, html_p.read_bytes(), width, height, fps)
        seg_p = cache_dir / f"{sid}_{digest}.mp4"
        need_render = force or (not seg_p.exists())
        if only_id and sid != only_id and seg_p.exists():
            need_render = False
        if need_render:
            _render_segment(
                html_p, seg_p, float(s["start"]), float(s["end"]),
                width, height, fps, s.get("seek_fn", "window.seek"),
            )
            rendered.append(sid)
        else:
            reused.append(sid)
        segment_paths.append(seg_p)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if first_shot_sample:
        s0 = shots[0]
        dur = float(s0["end"]) - float(s0["start"])
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(segment_paths[0])]
        if audio_path and audio_path.exists():
            cmd += ["-ss", f"{float(s0['start']):.3f}", "-t", f"{dur:.3f}", "-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest"]
        else:
            cmd += ["-c", "copy"]
        cmd += ["-movflags", "+faststart", str(out_path)]
        subprocess.run(cmd, check=True)
        return {"mode": "first_shot_sample", "rendered": rendered, "reused": reused, "output": str(out_path)}

    concat_txt = cache_dir / "concat_list.txt"
    concat_txt.write_text(build_concat_list(segment_paths), encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
    if audio_path and audio_path.exists():
        cmd += ["-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        cmd += ["-c", "copy"]
    cmd += ["-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    return {"mode": "full", "rendered": rendered, "reused": reused, "output": str(out_path)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Per-shot cached renderer & alpha overlay exporter")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--only", default="", help="Re-render only one shot ID (stitch with cached neighbors)")
    ap.add_argument("--first-shot-sample", action="store_true", help="Render only hero shot s1 with audio for fast sign-off")
    ap.add_argument("--alpha-shot", default="", help="Export one shot with transparent background")
    ap.add_argument("--alpha-fmt", choices=["webm", "mov"], default="webm")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    res = run_shot_render(
        manifest_path=args.manifest,
        cache_dir=args.cache_dir,
        out_path=args.out,
        only_id=args.only or None,
        first_shot_sample=args.first_shot_sample,
        alpha_shot=args.alpha_shot or None,
        alpha_fmt=args.alpha_fmt,
        force=args.force,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
