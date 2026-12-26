#!/usr/bin/env python3
"""
Open Video Studio v7.4.0 — Spatial Caption Engine (100% local, zero tokens).
Supports real face-aware & 3D-depth typography across 12 spatial placements:
  - behind_actor    -> 3-layer composite (BG -> Giant Text -> feathered `rembg` ONNX speaker FG)
  - above_head      -> YuNet face-locked coordinate right above speaker's head
  - chin_track      -> YuNet face-locked coordinate right beneath speaker's chin
  - curved_arc      -> Anti-aliased 4K curved rainbow arc PNG over head/product
  - curved_under    -> Anti-aliased 4K upward cradle arc PNG under chin/product
  - side_callout    -> Auto-picks empty side opposite the speaker's face
  - left_stack      -> Left-third vertical column
  - right_stack     -> Right-third vertical column
  - hook_to_bottom  -> Giant center hook (0-3s) transitioning to bottom body
  - top_banner      -> Clean floating upper-third headline bar
  - diagonal_tilt   -> Energetic -8 deg tilted creator caption
  - safe_bottom     -> Classic safe bottom zone

CPU-smart design (Intel HD 630 + 8 threads):
  - `behind_actor` runs `rembg` at half-res with feathered edge blur on the opening
    hook/headline window (default 3.2s) so it completes in ~12-18s on CPU while looking crisp!
"""
from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
_NO_WIN = 0x08000000 if os.name == "nt" else 0


def _load_font(size: int, bold: bool = True, impact: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = []
    if impact:
        cands += ["C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/ariblk.ttf"]
    if bold:
        cands += ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    else:
        cands += ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _hex_rgba(hx: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = (hx or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha
        except ValueError:
            pass
    return 250, 204, 21, alpha


def detect_face_box_norm(video: Path, sample_sec: float = 1.2) -> dict[str, float] | None:
    """Return normalized primary face box `{x, y, w, h, cx, cy}` via YuNet, or None."""
    if not YUNET_MODEL.exists() or not video.exists():
        return None
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return None
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    vw = max(1, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)))
    vh = max(1, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    idx = min(total - 1, max(0, int(sample_sec * fps)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        return None
    try:
        sw = 640
        sh = max(180, int(round(sw * vh / vw)))
        small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
        det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (sw, sh), 0.50)
        _, faces = det.detect(small)
        if faces is None or len(faces) == 0:
            return None
        best = max(faces, key=lambda f: f[2] * f[3])
        fx, fy, fw, fh = [float(v) for v in best[:4]]
        nx, ny, nw, nh = fx / sw, fy / sh, fw / sw, fh / sh
        return {"x": nx, "y": ny, "w": nw, "h": nh, "cx": nx + nw * 0.5, "cy": ny + nh * 0.5}
    except Exception:
        return None


def resolve_ass_placement(
    placement: str,
    width: int,
    height: int,
    face: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute exact ASS Alignment, MarginV, MarginL, MarginR, Angle & hook_center flag."""
    p = (placement or "safe_bottom").strip().lower()
    is_vert = height > width
    default_bottom = int(height * (0.24 if is_vert else 0.12))
    out: dict[str, Any] = {
        "alignment": 2,  # bottom-center
        "margin_v": default_bottom,
        "margin_l": int(width * 0.07),
        "margin_r": int(width * 0.07),
        "angle": 0,
        "hook_center": False,
    }
    if p == "above_head":
        out["alignment"] = 8  # top-center
        if face:
            head_top_px = int(height * max(0.03, face["y"] - 0.14))
            out["margin_v"] = max(int(height * 0.04), min(int(height * 0.34), head_top_px))
        else:
            out["margin_v"] = int(height * 0.10)
    elif p == "chin_track":
        if face:
            chin_y = face["y"] + face["h"] + 0.055
            y_px = int(height * min(0.84 if is_vert else 0.88, max(0.45, chin_y)))
            out["margin_v"] = max(int(height * 0.12), height - y_px)
        else:
            out["margin_v"] = int(height * 0.28)
    elif p == "top_banner":
        out["alignment"] = 8
        out["margin_v"] = int(height * 0.07)
    elif p == "left_stack":
        out["alignment"] = 4  # middle-left
        out["margin_l"] = int(width * 0.06)
        out["margin_r"] = int(width * 0.50)
        out["margin_v"] = int(height * 0.10)
    elif p == "right_stack":
        out["alignment"] = 6  # middle-right
        out["margin_l"] = int(width * 0.50)
        out["margin_r"] = int(width * 0.06)
        out["margin_v"] = int(height * 0.10)
    elif p == "side_callout":
        # Auto-pick the side opposite the speaker's face!
        face_on_left = bool(face and face["cx"] < 0.48)
        if face_on_left:
            out["alignment"] = 6
            out["margin_l"] = int(width * 0.48)
            out["margin_r"] = int(width * 0.06)
        else:
            out["alignment"] = 4
            out["margin_l"] = int(width * 0.06)
            out["margin_r"] = int(width * 0.48)
        out["margin_v"] = int(height * 0.08)
    elif p == "diagonal_tilt":
        out["alignment"] = 2
        out["angle"] = 8
        out["margin_v"] = int(height * 0.26)
    elif p == "hook_to_bottom":
        out["alignment"] = 2
        out["margin_v"] = default_bottom
        out["hook_center"] = True
    return out


def render_curved_arc_png(
    text: str,
    out_png: Path,
    width: int,
    height: int,
    *,
    accent_hex: str = "#facc15",
    invert: bool = False,
    y_center_frac: float = 0.24,
    outline_only: bool = False,
) -> Path | None:
    """Render ultra-sharp anti-aliased curved rainbow (or inverted smile) text PNG."""
    label = (text or "").strip().upper()[:26]
    if len(label) < 2:
        return None
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = min(width, height) / 1080.0
    fs = max(32, int(round(88 * scale)))
    font = _load_font(fs, bold=True, impact=True)
    # Draw individual glyphs on a crisp circular arc
    radius = max(180.0, min(width, height) * 0.42)
    cx = width / 2.0
    arc_cy = (height * y_center_frac) + (radius if not invert else -radius * 0.85)
    # Measure angular advance
    dummy = ImageDraw.Draw(canvas)
    widths = []
    for ch in label:
        bb = dummy.textbbox((0, 0), ch, font=font)
        widths.append(max(12.0, float(bb[2] - bb[0]) + fs * 0.14))
    total_w = sum(widths)
    max_span = math.radians(108)
    span = min(max_span, total_w / radius)
    acc_rgba = _hex_rgba(accent_hex, 255)
    cur_angle = -span / 2.0

    for ch, cw in zip(label, widths):
        d_ang = (cw / total_w) * span
        mid_ang = cur_angle + d_ang / 2.0
        cur_angle += d_ang
        if ch == " ":
            continue
        pad = int(fs * 0.9)
        tile = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        sw = max(2, int(round(5 * scale)))
        if outline_only:
            td.text((pad, pad), ch, font=font, fill=(255, 255, 255, 20), anchor="mm", stroke_width=sw, stroke_fill=acc_rgba)
        else:
            # Drop shadow + black outline + bright fill
            td.text((pad + int(4 * scale), pad + int(5 * scale)), ch, font=font, fill=(0, 0, 0, 175), anchor="mm")
            td.text((pad, pad), ch, font=font, fill=acc_rgba, anchor="mm", stroke_width=sw, stroke_fill=(8, 10, 14, 245))
        if not invert:
            rot_deg = -math.degrees(mid_ang)
            px = cx + radius * math.sin(mid_ang)
            py = arc_cy - radius * math.cos(mid_ang)
        else:
            rot_deg = math.degrees(mid_ang)
            px = cx + radius * math.sin(mid_ang)
            py = arc_cy + radius * math.cos(mid_ang)
        rot_tile = tile.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)
        canvas.alpha_composite(rot_tile, (int(round(px - rot_tile.width / 2)), int(round(py - rot_tile.height / 2))))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)
    return out_png if out_png.exists() else None


def render_behind_actor_text_png(
    text: str,
    out_png: Path,
    width: int,
    height: int,
    *,
    accent_hex: str = "#facc15",
    y_frac: float = 0.25,
    outline_only: bool = False,
) -> Path | None:
    """Render giant hero headline sized to span cleanly behind a speaker's head & shoulders."""
    label = (text or "").strip().upper()[:22]
    if not label:
        return None
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    target_w = width * 0.88
    fs = max(48, int(min(width, height) * 0.20))
    font = _load_font(fs, bold=True, impact=True)
    while fs > 42:
        bb = draw.textbbox((0, 0), label, font=font)
        if (bb[2] - bb[0]) <= target_w:
            break
        fs = int(fs * 0.90)
        font = _load_font(fs, bold=True, impact=True)
    pos = (width // 2, int(height * y_frac))
    acc_rgba = _hex_rgba(accent_hex, 255)
    sw = max(3, int(round(fs * 0.045)))
    if outline_only:
        draw.text(pos, label, font=font, fill=(255, 255, 255, 18), anchor="mm", stroke_width=sw, stroke_fill=(255, 255, 255, 235))
    else:
        draw.text((pos[0] + 6, pos[1] + 8), label, font=font, fill=(0, 0, 0, 140), anchor="mm")
        draw.text(pos, label, font=font, fill=acc_rgba, anchor="mm", stroke_width=sw, stroke_fill=(0, 0, 0, 210))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)
    return out_png if out_png.exists() else None


def composite_behind_actor_hook(
    src_video: Path,
    out_video: Path,
    headline: str,
    work_dir: Path,
    *,
    accent_hex: str = "#facc15",
    outline_only: bool = False,
    hook_sec: float = 3.2,
) -> tuple[bool, str]:
    """Composite giant bold text BEHIND the speaker during the opening hook using `rembg` ONNX."""
    try:
        from rembg import new_session, remove
    except Exception:
        return False, "rembg not installed"

    cap = cv2.VideoCapture(str(src_video))
    if not cap.isOpened():
        return False, "cannot open source video"
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    w = max(2, (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) // 2) * 2)
    h = max(2, (int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) // 2) * 2)
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    n_hook = min(total, max(12, int(round(min(hook_sec, 4.0) * fps))))

    face = detect_face_box_norm(src_video, sample_sec=0.8)
    y_frac = max(0.18, min(0.42, (face["y"] + face["h"] * 0.18) if face else 0.27))
    txt_png = work_dir / "behind_actor_text.png"
    if not render_behind_actor_text_png(headline, txt_png, w, h, accent_hex=accent_hex, y_frac=y_frac, outline_only=outline_only):
        cap.release()
        return False, "empty headline"
    txt_img = np.array(Image.open(txt_png).convert("RGBA"), dtype=np.float32)
    txt_rgb = txt_img[:, :, :3][:, :, ::-1]  # BGR
    txt_a_base = txt_img[:, :, 3:4] / 255.0

    # Half-resolution matte for fast CPU speed, feathered cleanly back to native resolution
    mw = min(512, w)
    mh = max(64, int(round(mw * h / w)))
    sess = new_session("u2netp")  # lightweight fast ONNX human/object matte!
    tmp_raw = work_dir / "behind_actor_hook_raw.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(tmp_raw), fourcc, fps, (w, h))

    # Refresh matte every 2 frames to double speed smoothly on CPU!
    last_alpha = None
    for i in range(n_hook):
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if frame.shape[1] != w or frame.shape[0] != h:
            frame = cv2.resize(frame, (w, h))
        if last_alpha is None or i % 2 == 0:
            small_rgb = cv2.cvtColor(cv2.resize(frame, (mw, mh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            m_out = remove(small_rgb, session=sess, only_mask=True)
            m_np = np.array(m_out, dtype=np.uint8)
            m_up = cv2.resize(m_np, (w, h), interpolation=cv2.INTER_LINEAR)
            m_soft = cv2.GaussianBlur(m_up, (7, 7), 0)
            last_alpha = (m_soft.astype(np.float32) / 255.0)[:, :, None]

        # Smooth fade-in / fade-out envelope on the background text
        fade = min(1.0, i / max(1.0, fps * 0.25)) * min(1.0, (n_hook - i) / max(1.0, fps * 0.35))
        ta = txt_a_base * fade
        bg_plus_txt = frame.astype(np.float32) * (1.0 - ta) + txt_rgb * ta
        # Put speaker foreground BACK ON TOP of the text!
        comp = bg_plus_txt * (1.0 - last_alpha) + frame.astype(np.float32) * last_alpha
        writer.write(np.clip(comp, 0, 255).astype(np.uint8))

    cap.release()
    writer.release()

    if not tmp_raw.exists() or tmp_raw.stat().st_size < 10_000:
        return False, "matte encode failed"

    # Splice the depth-composited opening back onto the original audio + full tail cleanly via FFmpeg
    r = subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src_video),
            "-i", str(tmp_raw),
            "-filter_complex",
            f"[1:v]setpts=PTS-STARTPTS,format=yuv420p[hk];[0:v][hk]overlay=0:0:enable='lt(t,{n_hook/fps:.3f})'[v]",
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(out_video),
        ],
        capture_output=True, text=True, timeout=180, creationflags=_NO_WIN,
    )
    if r.returncode == 0 and out_video.exists() and out_video.stat().st_size > 10_000:
        return True, "rembg (behind-actor 3D text)"
    return False, (r.stderr or "behind-actor mux failed")[:140]


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Render 4K curved arc or behind-actor 3D spatial text.")
    ap.add_argument("--mode", choices=["curved_arc", "curved_under", "behind_actor"], required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--video", default="", help="Source video (required for behind_actor)")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--accent", default="#facc15")
    ap.add_argument("--outline", action="store_true")
    ap.add_argument("--hook-sec", type=float, default=3.2)
    args = ap.parse_args()
    out_p = Path(args.out)
    if args.mode in ("curved_arc", "curved_under"):
        res = render_curved_arc_png(args.text, out_p, args.width, args.height, accent_hex=args.accent, invert=(args.mode == "curved_under"), outline_only=args.outline)
        print("CURVED_OK:" if res else "CURVED_FAIL:", out_p)
    else:
        if not args.video:
            raise SystemExit("--video is required for --mode behind_actor")
        ok, msg = composite_behind_actor_hook(Path(args.video), out_p, args.text, out_p.parent / "_ba_tmp", accent_hex=args.accent, outline_only=args.outline, hook_sec=args.hook_sec)
        print(f"BEHIND_ACTOR_{'OK' if ok else 'FAIL'}: {msg} -> {out_p}")


if __name__ == "__main__":
    main()
