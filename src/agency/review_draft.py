#!/usr/bin/env python3
"""
Watermarked Client Review Draft Exporter (zero AI tokens, FFmpeg native).
Adds:
  - Subtle semi-transparent centered approval watermark ("DRAFT — APPROVAL COPY")
  - Top-left burned-in timecode (HH:MM:SS:FF) so clients give exact revision timestamps
  - Uses Intel QSV / auto HW encoding when available for fast review turnarounds

Usage:
  python ovs.py draft-review --input master.mp4 --out draft.mp4 --text "DRAFT — APPROVAL COPY"
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def _pick_font() -> str:
    for c in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ):
        if Path(c).exists():
            return c
    return ""


def _esc_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def _esc_txt(s: str) -> str:
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _qsv_works() -> bool:
    try:
        r = subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=0.2",
            "-c:v", "h264_qsv", "-f", "null", "-",
        ], capture_output=True, timeout=8)
        return r.returncode == 0
    except Exception:
        return False


def export_review_draft(src: Path, out: Path, watermark: str = "DRAFT — APPROVAL COPY", timecode: bool = True, fps: int = 30) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    font = _pick_font()
    fopt = f":fontfile='{_esc_path(Path(font))}'" if font else ""
    vf = [
        f"drawtext=expansion=none:text='{_esc_txt(watermark)}'{fopt}:fontsize=max(26\\,min(w\\,h)/22):"
        f"fontcolor=white@0.28:x=(w-text_w)/2:y=(h-text_h)/2:shadowcolor=black@0.30:shadowx=2:shadowy=2",
    ]
    if timecode:
        vf.append(
            f"drawbox=x=18:y=18:w=220:h=42:color=black@0.58:t=fill,"
            f"drawtext=text='%{{pts\\:hms}}'{fopt}:fontsize=24:fontcolor=0xf5c96a:x=30:y=28"
        )
    enc = ["-c:v", "h264_qsv", "-global_quality", "24", "-pix_fmt", "nv12"] if _qsv_works() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p"]
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src), "-vf", ",".join(vf),
        *enc, "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"REVIEW_DRAFT_OK: {out} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--text", default="DRAFT — APPROVAL COPY")
    ap.add_argument("--no-timecode", action="store_true")
    args = ap.parse_args()
    export_review_draft(Path(args.input), Path(args.out), args.text, not args.no_timecode)


if __name__ == "__main__":
    main()
