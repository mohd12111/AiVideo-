#!/usr/bin/env python3
"""
Multi-Scene Builder for Open Video Studio (100% local, zero AI tokens).
Splits raw or continuous talking-head videos into distinct, varied editorial scenes:
  1. Detects real visual scene cuts (PySceneDetect / OpenCV HSV fallback)
  2. When a clip is a single continuous take (0 hard cuts), splits smartly at
     natural speech pauses (FFmpeg silencedetect) or pacing-guided beats
  3. Applies per-scene visual variation:
       - Alternating zoom/framing (1.00x Wide <-> 1.07x Medium Close-Up, face-safe
         upper-third bias via YuNet when present; clamped on <1080p footage)
       - Consistent brand LUT + gentle CAS clarity (grain=0, clarity-first)
       - Restrained auto-exposure correction when footage is dark/flat
  4. Saves individual scene clips + JPEG thumbnails + scenes_manifest.json into
     clients/<client>/02_auto_workspace/project_scenes/<ep>/<stem>_v<ver>_scenes/
  5. Assembles the full timeline cleanly using learned/directed transitions
     (hard cut, dissolve, luma fade, whip, zoom) with synced 48 kHz stereo audio.

Usage:
  python src/core/scene_builder.py --input raw.mp4 --scenes-dir out_scenes --out clean.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
_NO_WIN = 0x08000000 if os.name == "nt" else 0

XFADE_TRANSITIONS = {
    "hard_cut": "",
    "crisp_hard_cut": "",
    "cut": "",
    "dissolve": "fade",
    "smooth_dissolve": "fade",
    "crossfade": "fade",
    "luma_fade": "fadeblack",
    "film_burn": "fadewhite",
    "whip_left": "smoothleft",
    "whip_right": "smoothright",
    "zoom_in": "zoomin",
    "slide_left": "slideleft",
}

ROLE_NAMES = [
    "Hook",
    "Setup",
    "Key Point 1",
    "Key Point 2",
    "Key Point 3",
    "Deep Dive",
    "Highlight",
    "Proof / Demo",
    "Insight",
    "Recap",
    "Takeaway",
    "Closing / CTA",
]


def _esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def _probe_video(path: Path) -> dict[str, Any]:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True, creationflags=_NO_WIN)
    d = json.loads(r.stdout or "{}")
    vs = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    aus = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps_raw = str(vs.get("r_frame_rate") or "30/1")
    if "/" in fps_raw:
        num, den = fps_raw.split("/", 1)
        fps = float(num) / max(1.0, float(den or 1.0))
    else:
        fps = float(fps_raw or 30.0)
    return {
        "width": int(vs.get("width") or 1920),
        "height": int(vs.get("height") or 1080),
        "fps": round(fps, 3) if fps > 0 else 30.0,
        "duration": max(0.1, float((d.get("format") or {}).get("duration") or 0.1)),
        "has_audio": aus is not None,
    }


def _detect_qsv_available() -> bool:
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=6, creationflags=_NO_WIN,
        )
        return "h264_qsv" in (r.stdout or "")
    except Exception:
        return False


def _detect_face_anchor(src: Path, t_sec: float, w: int, h: int) -> tuple[float, float]:
    """Return normalized (fx, fy) face anchor point for upper-third safe zooming."""
    try:
        import cv2
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return 0.5, 0.36
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(t_sec * fps)))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return 0.5, 0.36
        if YUNET_MODEL.exists():
            det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (frame.shape[1], frame.shape[0]), score_threshold=0.52)
            _, faces = det.detect(frame)
            if faces is not None and len(faces) > 0:
                # Largest face wins
                best = max(faces, key=lambda f: float(f[2]) * float(f[3]))
                fx = (float(best[0]) + float(best[2]) * 0.5) / max(1.0, float(frame.shape[1]))
                fy = (float(best[1]) + float(best[3]) * 0.42) / max(1.0, float(frame.shape[0]))
                return max(0.25, min(0.75, fx)), max(0.18, min(0.55, fy))
    except Exception:
        pass
    return 0.5, 0.36


def _auto_exposure_expr(src: Path) -> str:
    """Gentle shadow/contrast lift only when source is genuinely dark or flat."""
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return ""
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        lumas, stds = [], []
        for frac in (0.18, 0.5, 0.82):
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, int(total * frac)))
            ok, f = cap.read()
            if ok and f is not None:
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                lumas.append(float(g.mean()))
                stds.append(float(g.std()))
        cap.release()
        if not lumas:
            return ""
        m, s = float(np.mean(lumas)), float(np.mean(stds))
        if m < 82:
            return "eq=brightness=0.055:contrast=1.06:gamma=1.08"
        if m < 104 and s < 52:
            return "eq=brightness=0.03:contrast=1.07:gamma=1.04"
        if m > 196:
            return "eq=brightness=-0.045:contrast=1.04:gamma=0.95"
        if s < 42:
            return "eq=contrast=1.06:saturation=1.04"
    except Exception:
        pass
    return ""


def _pacing_window(pacing: str) -> tuple[float, float]:
    p = (pacing or "auto").lower()
    if any(k in p for k in ("fast", "reel", "short", "high", "ad", "punch")):
        return 3.5, 5.5
    if any(k in p for k in ("calm", "doc", "slow", "wedding", "netflix")):
        return 7.5, 11.5
    return 5.0, 8.5


def _detect_visual_cuts(src: Path, dur: float, min_scene: float = 2.2) -> list[float]:
    """Return sorted interior cut timestamps (seconds) from real visual scene changes."""
    cuts: list[float] = []
    # 1. Try PySceneDetect first if available
    try:
        from scenedetect import ContentDetector, detect
        scenes = detect(str(src), ContentDetector(threshold=26.0, min_scene_len=int(min_scene * 24)))
        if len(scenes) >= 2:
            for _, end_tc in scenes[:-1]:
                t = float(end_tc.get_seconds())
                if min_scene <= t <= dur - min_scene:
                    cuts.append(round(t, 2))
            if cuts:
                return cuts
    except Exception:
        pass

    # 2. Fast OpenCV HSV histogram diff fallback
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return []
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        step = max(1, int(round(fps * 0.4)))
        prev_hist = None
        last_cut = 0.0
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                small = cv2.resize(frame, (160, 90))
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
                cv2.normalize(hist, hist)
                if prev_hist is not None:
                    diff = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                    t = idx / fps
                    if diff > 0.36 and (t - last_cut) >= min_scene and t <= dur - min_scene:
                        cuts.append(round(t, 2))
                        last_cut = t
                prev_hist = hist
            idx += 1
        cap.release()
    except Exception:
        pass
    return cuts


def _detect_silence_midpoints(src: Path, dur: float) -> list[float]:
    """Return pause midpoints suitable for splitting continuous speech cleanly."""
    try:
        r = subprocess.run([
            "ffmpeg", "-hide_banner", "-i", str(src),
            "-af", "silencedetect=noise=-31dB:d=0.35", "-f", "null", "-",
        ], capture_output=True, text=True, timeout=45, creationflags=_NO_WIN)
        starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", r.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", r.stderr)]
        mids = []
        for i, s in enumerate(starts):
            e = ends[i] if i < len(ends) else dur
            m = (s + e) * 0.5
            if 1.8 <= m <= dur - 1.8:
                mids.append(round(m, 2))
        return mids
    except Exception:
        return []


def plan_scenes(src: Path, dur: float, pacing: str = "auto") -> tuple[list[tuple[float, float]], str]:
    """Choose real visual cuts, silence-aligned beats, or balanced pacing beats."""
    if dur < 6.0:
        return [(0.0, round(dur, 2))], "single_short_clip"

    min_s, max_s = _pacing_window(pacing)
    target_s = (min_s + max_s) * 0.5

    visual_cuts = _detect_visual_cuts(src, dur, min_scene=max(2.0, min_s * 0.65))
    if len(visual_cuts) >= 2:
        pts = [0.0] + visual_cuts + [dur]
        # Subdivide any very long segment (> max_s * 1.9) into smaller beats
        final_pts = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            seg = b - a
            if seg > max_s * 1.9:
                n = max(2, int(round(seg / target_s)))
                for k in range(1, n):
                    final_pts.append(round(a + seg * (k / n), 2))
            final_pts.append(round(b, 2))
        return [(a, b) for a, b in zip(final_pts[:-1], final_pts[1:]) if b - a >= 1.2], "visual_cuts"

    # Continuous take (e.g. talking head): prefer natural speech pause midpoints!
    desired_n = max(2, min(10, int(round(dur / target_s))))
    ideal_cuts = [dur * (k / desired_n) for k in range(1, desired_n)]
    pauses = _detect_silence_midpoints(src, dur)
    if pauses:
        chosen: list[float] = []
        last = 0.0
        for target in ideal_cuts:
            cands = [p for p in pauses if abs(p - target) <= target_s * 0.55 and p - last >= max(2.2, min_s * 0.55) and dur - p >= 2.0]
            if cands:
                pick = min(cands, key=lambda p: abs(p - target))
                chosen.append(pick)
                last = pick
            elif target - last >= max(2.8, min_s * 0.65) and dur - target >= 2.2:
                chosen.append(round(target, 2))
                last = round(target, 2)
        if chosen:
            pts = [0.0] + sorted(set(chosen)) + [round(dur, 2)]
            return [(a, b) for a, b in zip(pts[:-1], pts[1:]) if b - a >= 1.2], "silence_beats"

    # Balanced pacing fallback
    pts = [0.0] + [round(t, 2) for t in ideal_cuts] + [round(dur, 2)]
    return [(a, b) for a, b in zip(pts[:-1], pts[1:]) if b - a >= 1.2], "pacing_beats"


def _role_for(idx: int, total: int) -> str:
    if idx == 0:
        return "Hook"
    if idx == total - 1 and total >= 2:
        return "Closing / CTA"
    if idx < len(ROLE_NAMES) - 1:
        return ROLE_NAMES[idx]
    return f"Beat {idx + 1}"


def _resolve_tx(tx_pref: str, idx: int, total: int) -> str:
    """Resolve transition name entering scene `idx`."""
    if idx == 0:
        return "none"
    pref = (tx_pref or "auto").lower().strip()
    if pref in ("hard_cut", "crisp_hard_cut", "cut"):
        return "hard_cut"
    if pref in XFADE_TRANSITIONS:
        return pref
    # Auto editorial rhythm: subtle alternating optical joins
    if idx == total - 1:
        return "luma_fade"
    return "dissolve" if idx % 2 == 1 else "hard_cut"


def build_multi_scene_edit(
    src: Path,
    scenes_dir: Path,
    clean_out: Path,
    *,
    prompt: str = "",
    pacing: str = "auto",
    transition_style: str = "auto",
    lut_path: Path | None = None,
    clarity: float = 0.14,
    fix_exposure: bool = True,
    target_lufs: float = -14.0,
    enable_split: bool = True,
    progress_cb: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Build real distinct scene clips + thumbnails + manifest + assembled clean timeline."""
    info = _probe_video(src)
    w, h, fps, dur, has_audio = info["width"], info["height"], info["fps"], info["duration"], info["has_audio"]
    even_w, even_h = (w // 2) * 2, (h // 2) * 2

    if progress_cb:
        progress_cb(18, "[2/4] Detecting scenes & speech beats...")

    if enable_split:
        ranges, method = plan_scenes(src, dur, pacing=pacing)
    else:
        ranges, method = [(0.0, round(dur, 2))], "single_pass"

    if scenes_dir.exists():
        shutil.rmtree(scenes_dir, ignore_errors=True)
    scenes_dir.mkdir(parents=True, exist_ok=True)
    clean_out.parent.mkdir(parents=True, exist_ok=True)

    # Detect exposure correction once on the source clip (consistent look across all scenes)
    exp_expr = _auto_exposure_expr(src) if fix_exposure else ""
    lut_expr = f"lut3d=file='{_esc_filter_path(lut_path)}':interp=tetrahedral" if (lut_path and lut_path.exists()) else ""
    cas_val = max(0.0, min(0.4, float(clarity)))
    cas_expr = f"cas=strength={cas_val:.2f}" if cas_val > 0.01 else ""

    # Zoom-safe ceiling (never blur sub-1080p footage!)
    allow_zoom = min(even_w, even_h) >= 1080 and len(ranges) >= 2
    max_zoom = 1.08 if min(even_w, even_h) >= 2160 else (1.06 if min(even_w, even_h) >= 1080 else 1.0)

    # Pick encoder: crisp libx264 (guaranteed compatibility across Intel HD 630 & CPU)
    # Keep fast preset + CRF 18 for crisp native/4K clarity & zero grain
    v_enc = [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    ]
    a_enc = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]

    scenes_meta: list[dict[str, Any]] = []
    clip_paths: list[Path] = []
    tx_list: list[str] = []
    total_n = len(ranges)

    # Base face anchor on first third of video for consistent framing on zoom scenes
    anchor_x, anchor_y = _detect_face_anchor(src, min(dur * 0.25, 4.0), even_w, even_h) if allow_zoom else (0.5, 0.38)

    for idx, (s_start, s_end) in enumerate(ranges):
        s_dur = max(0.4, s_end - s_start)
        num = idx + 1
        role = _role_for(idx, total_n)
        tx_in = _resolve_tx(transition_style, idx, total_n)
        tx_list.append(tx_in)

        # Alternating shot sizes so every scene feels purposefully edited
        if not allow_zoom:
            zoom = 1.0
            framing = "Wide (native)"
        elif idx == 0:
            zoom = 1.04
            framing = "Tight Hook (1.04x)"
        elif idx == total_n - 1:
            zoom = 1.0
            framing = "Wide Closing (1.00x)"
        elif idx % 2 == 1:
            zoom = max_zoom
            framing = f"Medium Close-Up ({zoom:.2f}x)"
        else:
            zoom = 1.0
            framing = "Wide Shot (1.00x)"

        vf_parts: list[str] = []
        if zoom > 1.005:
            cw = max(2, (int(round(even_w / zoom)) // 2) * 2)
            ch = max(2, (int(round(even_h / zoom)) // 2) * 2)
            cx = int(round(max(0.0, min(float(even_w - cw), anchor_x * even_w - cw / 2.0))))
            cy = int(round(max(0.0, min(float(even_h - ch), anchor_y * even_h - ch * 0.42))))
            vf_parts.append(f"crop={cw}:{ch}:{cx}:{cy}")
            vf_parts.append(f"scale={even_w}:{even_h}:flags=lanczos")
        else:
            vf_parts.append(f"scale={even_w}:{even_h}:flags=lanczos")

        if exp_expr:
            vf_parts.append(exp_expr)
        if lut_expr:
            vf_parts.append(lut_expr)
        # Subtle micro-contrast polish on emphasis (tight) scenes for cinematic rhythm
        if zoom > 1.02:
            vf_parts.append("eq=contrast=1.025")
        if cas_expr:
            vf_parts.append(cas_expr)
        vf_parts.append("setsar=1")
        vf = ",".join(vf_parts)

        clip_path = scenes_dir / f"scene_{num:02d}.mp4"
        thumb_path = scenes_dir / f"scene_{num:02d}.jpg"

        if progress_cb:
            pct = 24 + int(((idx + 1) / max(1, total_n)) * 42)
            progress_cb(pct, f"[3/4] Rendering Scene {num}/{total_n}: {role} ({framing})...")

        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{s_start:.3f}", "-t", f"{s_dur:.3f}",
            "-i", str(src),
            "-vf", vf,
            *v_enc,
        ]
        if has_audio:
            af = f"highpass=f=70,lowpass=f=15000,acompressor=threshold=-20dB:ratio=2.4:attack=15:release=140"
            cmd += ["-af", af, *a_enc]
        else:
            cmd += ["-an"]
        cmd += ["-movflags", "+faststart", str(clip_path)]

        r = subprocess.run(cmd, capture_output=True, text=True, timeout=240, creationflags=_NO_WIN)
        if r.returncode != 0 or not clip_path.exists():
            # Fallback without LUT/complex filter if a LUT file had an issue
            fb_vf = ",".join(p for p in vf_parts if not p.startswith("lut3d="))
            fb_cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{s_start:.3f}", "-t", f"{s_dur:.3f}",
                "-i", str(src), "-vf", fb_vf, *v_enc,
            ]
            if has_audio:
                fb_cmd += [*a_enc]
            else:
                fb_cmd += ["-an"]
            fb_cmd += ["-movflags", "+faststart", str(clip_path)]
            subprocess.run(fb_cmd, capture_output=True, text=True, timeout=240, check=True, creationflags=_NO_WIN)

        # Save crisp mid-scene JPEG thumbnail
        mid_t = min(max(0.1, s_dur * 0.4), max(0.1, s_dur - 0.1))
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{mid_t:.2f}", "-i", str(clip_path), "-frames:v", "1",
            "-vf", "scale=480:-2:flags=lanczos", "-q:v", "4", str(thumb_path),
        ], capture_output=True, timeout=15, creationflags=_NO_WIN)

        clip_paths.append(clip_path)
        scenes_meta.append({
            "index": num,
            "role": role,
            "start_sec": round(s_start, 2),
            "end_sec": round(s_end, 2),
            "duration_sec": round(s_dur, 2),
            "zoom": round(zoom, 2),
            "framing": framing,
            "transition_in": tx_in,
            "clip_rel": clip_path.relative_to(ROOT).as_posix() if ROOT in clip_path.resolve().parents else str(clip_path),
            "thumb_rel": thumb_path.relative_to(ROOT).as_posix() if thumb_path.exists() and ROOT in thumb_path.resolve().parents else "",
            "note": f"{role} · {framing}" + (f" · {tx_in.replace('_', ' ')} in" if tx_in not in ("none", "hard_cut") else ""),
        })

    if progress_cb:
        progress_cb(70, f"[3/4] Assembling {total_n} scenes into clean timeline...")

    # Assemble all scene clips cleanly (use xfade only when non-hard transitions exist)
    if len(clip_paths) == 1:
        shutil.copy2(str(clip_paths[0]), str(clean_out))
    else:
        has_xfade = any(XFADE_TRANSITIONS.get(t, "") for t in tx_list[1:])
        if not has_xfade or len(clip_paths) > 10:
            lst = scenes_dir / "concat.txt"
            lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clip_paths), encoding="utf-8")
            r_cat = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(lst),
                "-c", "copy", "-movflags", "+faststart", str(clean_out),
            ], capture_output=True, text=True, timeout=180, creationflags=_NO_WIN)
            if r_cat.returncode != 0 or not clean_out.exists():
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", str(lst),
                    *v_enc, *a_enc, "-movflags", "+faststart", str(clean_out),
                ], capture_output=True, text=True, timeout=240, check=True, creationflags=_NO_WIN)
        else:
            # Chain xfade / acrossfade cleanly for true cinema transitions
            tx_dur = 0.28
            inputs: list[str] = []
            durs: list[float] = []
            for p in clip_paths:
                inputs += ["-i", str(p)]
                durs.append(_probe_video(p)["duration"])
            fc_parts: list[str] = []
            for i in range(len(clip_paths)):
                fc_parts.append(f"[{i}:v]fps={fps:.3f},setsar=1,format=yuv420p[v{i}]")
                if has_audio:
                    fc_parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")

            cur_v = "v0"
            cur_a = "a0"
            cum_dur = durs[0]
            for i in range(1, len(clip_paths)):
                xf = XFADE_TRANSITIONS.get(tx_list[i], "") or "fade"
                td = min(tx_dur, durs[i - 1] * 0.28, durs[i] * 0.28)
                td = max(0.08, td) if XFADE_TRANSITIONS.get(tx_list[i], "") else 0.04
                offset = max(0.05, cum_dur - td)
                nxt_v = f"vx{i}"
                fc_parts.append(f"[{cur_v}][v{i}]xfade=transition={xf}:duration={td:.3f}:offset={offset:.3f}[{nxt_v}]")
                cur_v = nxt_v
                if has_audio:
                    nxt_a = f"ax{i}"
                    fc_parts.append(f"[{cur_a}][a{i}]acrossfade=d={td:.3f}:c1=tri:c2=tri[{nxt_a}]")
                    cur_a = nxt_a
                cum_dur = offset + durs[i]

            if has_audio:
                fc_parts.append(f"[{cur_a}]loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11[aout]")
                maps = ["-map", f"[{cur_v}]", "-map", "[aout]"]
            else:
                maps = ["-map", f"[{cur_v}]"]

            r_xf = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                *inputs, "-filter_complex", ";".join(fc_parts),
                *maps, *v_enc, *(a_enc if has_audio else ["-an"]),
                "-movflags", "+faststart", str(clean_out),
            ], capture_output=True, text=True, timeout=300, creationflags=_NO_WIN)
            if r_xf.returncode != 0 or not clean_out.exists():
                # Safe lossless concat fallback if filter graph fails
                lst = scenes_dir / "concat.txt"
                lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clip_paths), encoding="utf-8")
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(clean_out),
                ], capture_output=True, text=True, timeout=180, check=True, creationflags=_NO_WIN)

    final_info = _probe_video(clean_out)
    avg_sec = round(sum(s["duration_sec"] for s in scenes_meta) / max(1, len(scenes_meta)), 1)
    manifest = {
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "source_rel": src.relative_to(ROOT).as_posix() if ROOT in src.resolve().parents else str(src),
        "clean_rel": clean_out.relative_to(ROOT).as_posix() if ROOT in clean_out.resolve().parents else str(clean_out),
        "prompt": prompt,
        "method": method,
        "pacing": pacing,
        "transition_style": transition_style,
        "lut": lut_path.name if lut_path else "",
        "clarity": round(cas_val, 2),
        "target_lufs": target_lufs,
        "scene_count": len(scenes_meta),
        "avg_sec": avg_sec,
        "resolution": f"{final_info['width']}x{final_info['height']}",
        "fps": final_info["fps"],
        "total_duration": round(final_info["duration"], 2),
        "transitions_used": sorted({t for t in tx_list[1:] if t}),
        "scenes": scenes_meta,
    }
    manifest_path = scenes_dir / "scenes_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest["manifest_rel"] = manifest_path.relative_to(ROOT).as_posix() if ROOT in manifest_path.resolve().parents else str(manifest_path)
    print(f"SCENES_OK: {len(scenes_meta)} scene(s) ({method}, avg {avg_sec}s) -> {clean_out}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Build multi-scene video edit with per-scene framing & transitions")
    ap.add_argument("--input", required=True)
    ap.add_argument("--scenes-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--pacing", default="auto")
    ap.add_argument("--transition", default="auto")
    ap.add_argument("--lut", default="")
    ap.add_argument("--clarity", type=float, default=0.14)
    ap.add_argument("--fix-exposure", action="store_true")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--no-split", action="store_true")
    args = ap.parse_args()

    lut_p = Path(args.lut) if args.lut else None
    build_multi_scene_edit(
        Path(args.input),
        Path(args.scenes_dir),
        Path(args.out),
        prompt=args.prompt,
        pacing=args.pacing,
        transition_style=args.transition,
        lut_path=lut_p,
        clarity=args.clarity,
        fix_exposure=args.fix_exposure,
        target_lufs=args.target_lufs,
        enable_split=not args.no_split,
    )


if __name__ == "__main__":
    main()
