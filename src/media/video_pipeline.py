#!/usr/bin/env python3
"""
Universal Product & Business Video Pipeline
Works for any product or business (configurable via presets/*.json).

Pipeline steps:
  1. Discover raw clips inside 01_raw_uploads/<video_folder>/ sorted naturally (1, 2, 3, ..., 10).
  2. Analyze each clip (ffprobe specs, audio loudness/silence, OpenCV brightness/sharpness,
     PySceneDetect shot cuts, labeled contact sheet PNG).
  3. Normalize resolution/FPS/codec/audio (including silent clips) and merge 1 -> 2 -> 3.
  4. Apply restrained human-grade polish (optional vid.stab stabilization, light denoise,
     EBU R128 loudness normalization, subtle grain match) and export a fast preview MP4.

Usage:
  python scripts/video_pipeline.py video_01
  python scripts/video_pipeline.py video_01 --preset industrial_mechanical --aspect 9:16
  python scripts/video_pipeline.py video_01 --transition fade --stabilize
  python scripts/video_pipeline.py video_01 --analyze-only
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
ASPECT_MAP = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}


def resolve_tool(name: str) -> str:
    """Find ffmpeg/ffprobe on PATH or common WinGet install locations."""
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        winget_root = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            matches = list(winget_root.rglob(f"{name}.exe"))
            if matches:
                return str(matches[0])
    raise FileNotFoundError(
        f"'{name}' not found. Install FFmpeg (e.g. winget install Gyan.FFmpeg) and ensure it is on PATH."
    )


FFMPEG = resolve_tool("ffmpeg")
FFPROBE = resolve_tool("ffprobe")


def natural_sort_key(path: Path) -> list[Any]:
    """Sort 1.mp4, 2.mp4, 10.mp4 in true numeric order."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.stem)]


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=check)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def probe_clip(path: Path) -> dict[str, Any]:
    cmd = [
        FFPROBE,
        "-v", "error",
        "-show_format",
        "-show_streams",
        "-of", "json",
        str(path),
    ]
    proc = run_cmd(cmd)
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float(data.get("format", {}).get("duration") or (v_stream or {}).get("duration") or 0.0)
    fps = 30.0
    width = height = 0
    rotation = 0
    if v_stream:
        width = int(v_stream.get("width") or 0)
        height = int(v_stream.get("height") or 0)
        rate = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1"
        if "/" in rate:
            num, den = rate.split("/", 1)
            if float(den) > 0:
                fps = round(float(num) / float(den), 3)
        for sd in v_stream.get("side_data_list", []):
            if "rotation" in sd:
                rotation = int(sd["rotation"])
        tags = v_stream.get("tags", {})
        if "rotate" in tags:
            rotation = int(tags["rotate"])
        if abs(rotation) in (90, 270):
            width, height = height, width

    return {
        "file": path.name,
        "path": str(path),
        "duration_sec": round(duration, 3),
        "size_mb": round(path.stat().st_size / (1024 * 1024), 2),
        "width": width,
        "height": height,
        "fps": fps,
        "rotation": rotation,
        "video_codec": (v_stream or {}).get("codec_name"),
        "pix_fmt": (v_stream or {}).get("pix_fmt"),
        "has_audio": a_stream is not None,
        "audio_codec": (a_stream or {}).get("codec_name"),
        "sample_rate": int((a_stream or {}).get("sample_rate") or 0),
        "channels": int((a_stream or {}).get("channels") or 0),
    }


def analyze_audio(path: Path, has_audio: bool) -> dict[str, Any]:
    if not has_audio:
        return {"mean_volume_db": None, "max_volume_db": None, "silence_segments": [], "note": "No audio stream"}

    cmd = [
        FFMPEG, "-hide_banner", "-i", str(path),
        "-af", "volumedetect,silencedetect=noise=-35dB:d=0.7",
        "-f", "null", "-",
    ]
    proc = run_cmd(cmd, check=False)
    stderr = proc.stderr

    mean_match = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", stderr)
    max_match = re.search(r"max_volume:\s*([-\d.]+)\s*dB", stderr)
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", stderr)]
    silences = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        silences.append({"start": round(s, 2), "end": round(e, 2) if e is not None else None})

    return {
        "mean_volume_db": float(mean_match.group(1)) if mean_match else None,
        "max_volume_db": float(max_match.group(1)) if max_match else None,
        "silence_segments": silences,
    }


def analyze_visuals_and_contact_sheet(path: Path, out_image: Path, cols: int = 3, rows: int = 2) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return {"error": "Unable to open clip with OpenCV"}

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    sample_count = cols * rows
    if total_frames <= 0:
        cap.release()
        return {"error": "Zero frames"}

    indices = [min(total_frames - 1, int(total_frames * (i + 0.5) / sample_count)) for i in range(sample_count)]
    brightness_vals: list[float] = []
    contrast_vals: list[float] = []
    sharpness_vals: list[float] = []
    warmth_vals: list[float] = []
    tiles: list[Image.Image] = []

    tile_w, tile_h = 420, 236
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness_vals.append(float(gray.mean()))
        contrast_vals.append(float(gray.std()))
        sharpness_vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        b, g, r = cv2.split(frame)
        warmth_vals.append(float(r.mean() - b.mean()))

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        img.thumbnail((tile_w, tile_h))
        canvas = Image.new("RGB", (tile_w, tile_h), (18, 20, 24))
        canvas.paste(img, ((tile_w - img.width) // 2, (tile_h - img.height) // 2))
        draw = ImageDraw.Draw(canvas)
        ts = idx / fps
        label = f"{path.stem}  |  {ts:.2f}s"
        draw.rectangle((6, 6, 175, 28), fill=(0, 0, 0))
        draw.text((12, 11), label, fill=(240, 244, 248))
        tiles.append(canvas)

    cap.release()

    if tiles:
        sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (12, 14, 18))
        for i, tile in enumerate(tiles):
            x = (i % cols) * tile_w
            y = (i // cols) * tile_h
            sheet.paste(tile, (x, y))
        out_image.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_image, quality=88)

    mean_bright = round(float(np.mean(brightness_vals)), 1) if brightness_vals else 0.0
    mean_contrast = round(float(np.mean(contrast_vals)), 1) if contrast_vals else 0.0
    mean_sharp = round(float(np.mean(sharpness_vals)), 1) if sharpness_vals else 0.0
    mean_warmth = round(float(np.mean(warmth_vals)), 1) if warmth_vals else 0.0

    flags: list[str] = []
    if mean_bright < 65:
        flags.append("underexposed_dark")
    elif mean_bright > 195:
        flags.append("overexposed_bright")
    if mean_contrast < 35:
        flags.append("flat_low_contrast")
    if mean_sharp < 45:
        flags.append("soft_or_blurry")

    return {
        "brightness_0_255": mean_bright,
        "contrast_std": mean_contrast,
        "sharpness_laplacian": mean_sharp,
        "warmth_r_minus_b": mean_warmth,
        "quality_flags": flags,
        "contact_sheet": str(out_image),
    }


def detect_scenes(path: Path) -> list[dict[str, float]]:
    """Run PySceneDetect if installed; return shot boundaries cleanly."""
    try:
        from scenedetect import ContentDetector, detect
    except ImportError:
        return []
    try:
        scenes = detect(str(path), ContentDetector(threshold=27.0))
        return [
            {"start_sec": round(s.get_seconds(), 2), "end_sec": round(e.get_seconds(), 2)}
            for s, e in scenes
        ]
    except Exception:
        return []


def choose_target_size(clips: list[dict[str, Any]], aspect: str, allow_upscale: bool = False) -> tuple[int, int]:
    first = clips[0]
    sw, sh = int(first["width"] or 0), int(first["height"] or 0)
    if aspect in ASPECT_MAP:
        tw, th = ASPECT_MAP[aspect]
        if not allow_upscale and sw > 0 and sh > 0 and min(sw, sh) < min(tw, th):
            # Never silently stretch low-res footage up to 1080p/4K (makes soft clips blurrier!)
            nw, nh = (sw // 2) * 2, (sh // 2) * 2
            print(f"INFO: Source is {sw}x{sh}; keeping native {nw}x{nh} (pass --allow-upscale to enlarge).")
            return (nw, nh)
        return (tw, th)
    if sw > 0 and sh > 0:
        # Preserve TRUE native resolution (e.g. 4K 2160x3840 stays 4K — never silently downscale!)
        return (max(2, (sw // 2) * 2), max(2, (sh // 2) * 2))
    return (2160, 3840)


_HAS_ZSCALE: bool | None = None


def _has_zscale() -> bool:
    global _HAS_ZSCALE
    if _HAS_ZSCALE is None:
        r = subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True)
        _HAS_ZSCALE = " zscale " in r.stdout
    return _HAS_ZSCALE


def build_normalize_filter(width: int, height: int, fps: int, grain: float, stabilize_trf: Path | None, auto_eq: bool, src_w: int = 0, src_h: int = 0) -> str:
    if _has_zscale() and src_w > 0 and src_h > 0:
        ratio = min(width / src_w, height / src_h)
        fw = max(2, int(round((src_w * ratio) / 2.0)) * 2)
        fh = max(2, int(round((src_h * ratio) / 2.0)) * 2)
        scale_flt = f"zscale=w={fw}:h={fh}:filter=spline36:dither=error_diffusion"
    else:
        scale_flt = f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos"
    filters = [
        scale_flt,
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0F1216",
        f"fps={fps}",
        "setsar=1",
    ]
    if stabilize_trf is not None:
        escaped = str(stabilize_trf).replace("\\", "/").replace(":", "\\:")
        filters.append(f"vidstabtransform=input='{escaped}':smoothing=12:optzoom=1")
    if auto_eq:
        filters.append("eq=contrast=1.04:saturation=1.03")
    if grain > 0:
        strength = max(1, min(10, int(round(grain * 2.5))))
        filters.append(f"noise=alls={strength}:allf=t+u")
    filters.append("format=yuv420p")
    return ",".join(filters)


def normalize_clip(
    clip: dict[str, Any],
    out_path: Path,
    width: int,
    height: int,
    fps: int,
    grain: float,
    stabilize: bool,
    denoise: str,
    work_dir: Path,
) -> None:
    src = Path(clip["path"])
    trf_path: Path | None = None
    if stabilize:
        trf_path = work_dir / f"{src.stem}.trf"
        escaped = str(trf_path).replace("\\", "/").replace(":", "\\:")
        detect_cmd = [
            FFMPEG, "-y", "-hide_banner", "-i", str(src),
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,vidstabdetect=shakiness=5:accuracy=12:result='{escaped}'",
            "-f", "null", "-",
        ]
        run_cmd(detect_cmd)

    auto_eq = "flat_low_contrast" in clip.get("visual", {}).get("quality_flags", [])
    vf = build_normalize_filter(width, height, fps, grain, trf_path, auto_eq, src_w=int(clip.get("width") or 0), src_h=int(clip.get("height") or 0))

    cmd = [FFMPEG, "-y", "-hide_banner", "-i", str(src)]
    if clip["has_audio"]:
        af_parts = ["aresample=48000", "aformat=sample_fmts=fltp:channel_layouts=stereo"]
        if denoise == "light":
            af_parts.append("highpass=f=60,afftdn=nf=-25")
        elif denoise == "strong":
            af_parts.append("highpass=f=80,afftdn=nf=-20")
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-vf", vf, "-af", ",".join(af_parts)]
    else:
        # Generate silent stereo track so concat/xfade never fails on silent B-roll.
        cmd += [
            "-f", "lavfi", "-t", str(max(0.1, clip["duration_sec"])), "-i", "anullsrc=r=48000:cl=stereo",
            "-map", "0:v:0", "-map", "1:a:0", "-vf", vf, "-shortest",
        ]

    cmd += [
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart",
        str(out_path),
    ]
    run_cmd(cmd)


def merge_clips(
    normalized_paths: list[Path],
    durations: list[float],
    out_merged: Path,
    transition: str,
    transition_dur: float,
    work_dir: Path,
) -> None:
    if len(normalized_paths) == 1:
        shutil.copy2(normalized_paths[0], out_merged)
        return

    if transition == "fade" and all(d > transition_dur * 2.2 for d in durations):
        cmd = [FFMPEG, "-y", "-hide_banner"]
        for p in normalized_paths:
            cmd += ["-i", str(p)]
        filter_parts: list[str] = []
        v_prev = "[0:v]"
        a_prev = "[0:a]"
        offset = durations[0] - transition_dur
        for i in range(1, len(normalized_paths)):
            v_out = f"[v{i}]" if i < len(normalized_paths) - 1 else "[vout]"
            a_out = f"[a{i}]" if i < len(normalized_paths) - 1 else "[aout]"
            filter_parts.append(
                f"{v_prev}[{i}:v]xfade=transition=fade:duration={transition_dur:.3f}:offset={offset:.3f}{v_out}"
            )
            filter_parts.append(
                f"{a_prev}[{i}:a]acrossfade=d={transition_dur:.3f}:c1=tri:c2=tri{a_out}"
            )
            v_prev, a_prev = v_out, a_out
            if i < len(normalized_paths) - 1:
                offset += durations[i] - transition_dur

        cmd += [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart",
            str(out_merged),
        ]
        run_cmd(cmd)
        return

    # Clean hard cuts via concat demuxer (fast, lossless re-stitch).
    concat_file = work_dir / "concat_list.txt"
    lines = [f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in normalized_paths]
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd = [
        FFMPEG, "-y", "-hide_banner",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(out_merged),
    ]
    run_cmd(cmd)


def render_preview(merged_path: Path, preview_path: Path, width: int, height: int, normalize_loudness: bool, target_lufs: float, fast_preview: bool = False) -> None:
    if fast_preview:
        scale_factor = min(1.0, 1280.0 / max(width, height))
        pw = int(round((width * scale_factor) / 2)) * 2
        ph = int(round((height * scale_factor) / 2)) * 2
        vf = f"scale={pw}:{ph},format=yuv420p"
    else:
        # Keep FULL native / 4K resolution on previews by default — never silently blur to 720p!
        vf = "format=yuv420p"

    cmd = [FFMPEG, "-y", "-hide_banner", "-i", str(merged_path), "-vf", vf]
    if normalize_loudness:
        cmd += ["-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11"]
    cmd += [
        "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart",
        str(preview_path),
    ]
    run_cmd(cmd)


def write_summary_md(report: dict[str, Any], out_md: Path) -> None:
    lines = [
        f"# Analysis Report: `{report['video_folder']}`",
        "",
        f"- **Preset:** `{report['preset']['id']}` ({report['preset']['name']})",
        f"- **Target Output:** `{report['target_width']}×{report['target_height']}` @ `{report['target_fps']} fps` (`{report['transition']}`)",
        f"- **Total Raw Clips Merged (in order):** {len(report['clips'])}",
        f"- **Estimated Raw Duration:** {report['total_raw_duration_sec']:.2f} s",
        "",
        "## Clips (Merge Order)",
        "",
        "| # | File | Duration | Resolution | FPS | Audio | Mean dB | Quality Flags | Scene Cuts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for i, c in enumerate(report["clips"], 1):
        a = c["audio"]
        v = c["visual"]
        flags = ", ".join(v.get("quality_flags", [])) or "ok"
        mean_db = f"{a['mean_volume_db']:.1f}" if a.get("mean_volume_db") is not None else "silent"
        cuts = len(c.get("scene_cuts", []))
        lines.append(
            f"| {i} | `{c['file']}` | {c['duration_sec']:.2f}s | {c['width']}×{c['height']} | {c['fps']} | {'yes' if c['has_audio'] else 'no'} | {mean_db} | {flags} | {cuts} |"
        )

    lines += ["", "## Outputs"]
    if report.get("merged_output"):
        lines.append(f"- **Merged rough cut:** `{report['merged_output']}`")
    if report.get("preview_output"):
        lines.append(f"- **Draft preview:** `{report['preview_output']}`")
    lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Universal product & business video analyze/merge/preview pipeline.")
    parser.add_argument("video_folder", help="Project name, '<client>/<project>', or full folder path")
    parser.add_argument("--client", default="", help="Client slug inside clients/ (auto-inferred if unambiguous)")
    parser.add_argument("--preset", help="Preset id from presets/ (overrides brief.json)")
    parser.add_argument("--aspect", choices=["auto", "16:9", "9:16", "1:1", "4:5"], help="Output aspect ratio (default: auto native)")
    parser.add_argument("--fps", type=int, help="Target FPS (default: preserve primary source clip FPS)")
    parser.add_argument("--transition", choices=["cut", "fade"], help="Transition between merged clips")
    parser.add_argument("--stabilize", action="store_true", help="Enable two-pass vid.stab stabilization")
    parser.add_argument("--grain", type=float, default=0.0, help="Optional film grain amount (default: 0.0 crisp)")
    parser.add_argument("--no-grain", action="store_true", help="Explicitly disable film grain")
    parser.add_argument("--allow-upscale", action="store_true", help="Allow enlarging sub-target source clips")
    parser.add_argument("--fast-preview", action="store_true", help="Downscale preview to 1280px max for quick draft checks")
    parser.add_argument("--analyze-only", action="store_true", help="Only analyze clips and generate contact sheets")
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
    from paths import resolve_project

    root = Path(__file__).resolve().parents[2]
    try:
        proj = resolve_project(args.video_folder, client=args.client or None, must_exist=True)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    proj.ensure()
    raw_dir = proj.raw_dir
    video_name = proj.project
    clips_paths = sorted(
        [p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS],
        key=natural_sort_key,
    )
    if not clips_paths:
        print(f"ERROR: No video files ({', '.join(sorted(VIDEO_EXTS))}) found in {raw_dir}", file=sys.stderr)
        return 1

    brief_path = raw_dir / "brief.json"
    brief: dict[str, Any] = load_json(brief_path) if brief_path.exists() else {}

    preset_id = args.preset or brief.get("preset") or "general_clean"
    preset_path = root / "presets" / f"{preset_id}.json"
    if not preset_path.exists():
        print(f"WARNING: Preset '{preset_id}' not found, falling back to 'general_clean'.", file=sys.stderr)
        preset_path = root / "presets" / "general_clean.json"
    preset = load_json(preset_path)

    aspect = args.aspect or brief.get("aspect_ratio") or "auto"
    transition = args.transition or brief.get("transition") or "cut"
    transition_dur = float(brief.get("transition_duration_sec") or 0.35)
    stabilize = args.stabilize or bool(brief.get("stabilize", False))
    denoise = brief.get("audio_denoise") or "light"
    normalize_loudness = bool(brief.get("normalize_loudness", True))
    target_lufs = float(preset.get("editing", {}).get("target_lufs", -14))
    want_grain = (not args.no_grain) and (args.grain > 0 or bool(brief.get("add_subtle_grain", False)))
    grain = float(args.grain if args.grain > 0 else preset.get("editing", {}).get("grain_amount", 0.0)) if want_grain else 0.0

    analysis_dir = proj.analysis_dir
    contact_dir = analysis_dir / "contact_sheets"
    work_dir = analysis_dir / "_work"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{proj.client}/{video_name}] Found {len(clips_paths)} clips in order: {[p.name for p in clips_paths]}")
    clips_info: list[dict[str, Any]] = []
    for p in clips_paths:
        print(f"  Analyzing {p.name}...")
        info = probe_clip(p)
        info["audio"] = analyze_audio(p, info["has_audio"])
        info["visual"] = analyze_visuals_and_contact_sheet(p, contact_dir / f"{p.stem}_sheet.jpg")
        info["scene_cuts"] = detect_scenes(p)
        clips_info.append(info)

    # Preserve native FPS of primary clip unless user/brief explicitly overrides it
    src_fps = int(round(clips_info[0]["fps"])) if clips_info[0]["fps"] > 0 else 30
    fps = args.fps or int(brief.get("target_fps") or src_fps)

    # Never add grain to already-soft footage
    if grain > 0 and any("soft_or_blurry" in c.get("visual", {}).get("quality_flags", []) for c in clips_info):
        print("INFO: Soft footage detected — skipping film grain to keep image clean.")
        grain = 0.0

    width, height = choose_target_size(clips_info, aspect, allow_upscale=args.allow_upscale)
    report: dict[str, Any] = {
        "client": proj.client,
        "video_folder": video_name,
        "preset": {"id": preset["id"], "name": preset["name"]},
        "target_width": width,
        "target_height": height,
        "target_fps": fps,
        "transition": transition,
        "total_raw_duration_sec": round(sum(c["duration_sec"] for c in clips_info), 3),
        "brief": brief,
        "clips": clips_info,
    }

    if not args.analyze_only:
        norm_paths: list[Path] = []
        durations: list[float] = []
        for i, c in enumerate(clips_info, 1):
            norm_out = work_dir / f"norm_{i:03d}_{Path(c['file']).stem}.mp4"
            print(f"  Normalizing [{i}/{len(clips_info)}] {c['file']} -> {width}x{height}@{fps}...")
            normalize_clip(c, norm_out, width, height, fps, grain, stabilize, denoise, work_dir)
            norm_paths.append(norm_out)
            durations.append(c["duration_sec"])

        merged_out = proj.merged_video
        merged_out.parent.mkdir(parents=True, exist_ok=True)
        print(f"  Merging {len(norm_paths)} clips ({transition}) -> {merged_out.name}...")
        merge_clips(norm_paths, durations, merged_out, transition, transition_dur, work_dir)

        preview_out = proj.preview_video
        preview_out.parent.mkdir(parents=True, exist_ok=True)
        print(f"  Rendering {'fast 720p' if args.fast_preview else 'full-res'} preview -> {preview_out.name}...")
        render_preview(merged_out, preview_out, width, height, normalize_loudness, target_lufs, fast_preview=args.fast_preview)

        report["merged_output"] = str(merged_out)
        report["preview_output"] = str(preview_out)

    (analysis_dir / "analysis_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_summary_md(report, analysis_dir / "analysis_summary.md")
    print(f"[{video_name}] Done! Summary: {analysis_dir / 'analysis_summary.md'}")
    if report.get("preview_output"):
        print(f"[{video_name}] Preview: {report['preview_output']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
