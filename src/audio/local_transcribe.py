#!/usr/bin/env python3
"""
100% Local Offline Transcription & Frameless Editorial Subtitle Generator
Uses faster-whisper (zero cloud API, zero AI tokens).

Outputs (saved in 03_analysis_and_scripts/<name>/):
  - transcript.json  (segment + word-level timestamps)
  - captions.srt     (standard subtitle sidecar)
  - captions.ass     (clean frameless editorial style — no heavy AI pill boxes!)

Usage:
  python scripts/local_transcribe.py "02_merged_rough_cuts/video_01_merged.mp4"
  python scripts/local_transcribe.py path/to/video.mp4 --model small --lang en
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np


def decode_audio_ffmpeg(media_path: Path, sample_rate: int = 16000) -> np.ndarray:
    """Decode any video/audio file to mono float32 PCM via FFmpeg (bypasses PyAV version mismatches)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg and os.name == "nt":
        winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            matches = list(winget_root.rglob("ffmpeg.exe"))
            if matches:
                ffmpeg = str(matches[0])
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg not found on PATH.")
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(media_path), "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)


def fmt_srt_time(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def chunk_words(words: list[dict], max_words: int = 5, max_gap: float = 0.45) -> list[dict]:
    groups: list[dict] = []
    cur: list[dict] = []
    for w in words:
        if cur and (len(cur) >= max_words or (w["start"] - cur[-1]["end"]) > max_gap):
            groups.append({
                "start": cur[0]["start"],
                "end": cur[-1]["end"],
                "text": " ".join(x["word"].strip() for x in cur).strip(),
            })
            cur = []
        cur.append(w)
        if w["word"].strip().endswith((".", "?", "!")):
            groups.append({
                "start": cur[0]["start"],
                "end": cur[-1]["end"],
                "text": " ".join(x["word"].strip() for x in cur).strip(),
            })
            cur = []
    if cur:
        groups.append({
            "start": cur[0]["start"],
            "end": cur[-1]["end"],
            "text": " ".join(x["word"].strip() for x in cur).strip(),
        })
    return groups


def write_ass(groups: list[dict], out_path: Path, play_res_x: int = 1080, play_res_y: int = 1920) -> None:
    """Clean frameless editorial subtitle style (soft natural shadow, zero boxy AI pills)."""
    margin_v = int(play_res_y * 0.22) if play_res_y > play_res_x else int(play_res_y * 0.08)
    font_size = 54 if play_res_y > play_res_x else 46
    header = f"""[Script Info]
Title: Frameless Editorial Captions
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00F8FAFC,&H0000FFFF,&H00090C11,&H80090C11,-1,0,0,0,100,100,0,0,1,2.5,2.0,2,90,90,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.rstrip()]
    for g in groups:
        text = g["text"].replace("\n", " ").replace("{", "(").replace("}", ")")
        lines.append(
            f"Dialogue: 0,{fmt_ass_time(g['start'])},{fmt_ass_time(g['end'])},Default,,0,0,0,,{text}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline zero-token word-level transcription (faster-whisper).")
    parser.add_argument("media", help="Path to input video or audio file")
    parser.add_argument("--out-dir", help="Output folder (default: client 02_auto_workspace/analysis_and_scripts/<stem>/)")
    parser.add_argument("--model", default="base", help="Whisper model size: tiny, base, small, medium (default: base)")
    parser.add_argument("--lang", default=None, help="Optional language code (e.g., en, hi)")
    parser.add_argument("--max-words", type=int, default=5, help="Max words per caption phrase (default: 5)")
    parser.add_argument("--vertical", action="store_true", help="Format ASS resolution for 1080x1920 vertical")
    args = parser.parse_args()

    media_path = Path(args.media).resolve()
    if not media_path.exists():
        print(f"ERROR: File not found: {media_path}", file=sys.stderr)
        return 1

    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
        from paths import resolve_project
        out_dir = resolve_project(str(media_path), must_exist=False).analysis_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("ERROR: Optional package 'faster-whisper' is not installed. Run: pip install -r requirements-transcribe.txt", file=sys.stderr)
        return 1

    print(f"Decoding audio via FFmpeg & loading local faster-whisper '{args.model}' (CPU int8, zero API tokens)...")
    audio_np = decode_audio_ffmpeg(media_path, sample_rate=16000)
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments_gen, info = model.transcribe(
        audio_np,
        language=args.lang,
        word_timestamps=True,
        vad_filter=True,
    )

    segments_out: list[dict] = []
    all_words: list[dict] = []
    for seg in segments_gen:
        seg_words = [
            {"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3)}
            for w in (seg.words or [])
        ]
        all_words.extend(seg_words)
        segments_out.append({
            "start": round(seg.start, 3),
            "end": round(seg.end, 3),
            "text": seg.text.strip(),
            "words": seg_words,
        })

    groups = chunk_words(all_words, max_words=args.max_words)

    payload = {
        "source": str(media_path),
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "duration_sec": round(info.duration, 3),
        "segments": segments_out,
        "caption_groups": groups,
    }
    (out_dir / "transcript.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    srt_lines = []
    for i, g in enumerate(groups, 1):
        srt_lines.append(f"{i}\n{fmt_srt_time(g['start'])} --> {fmt_srt_time(g['end'])}\n{g['text']}\n")
    (out_dir / "captions.srt").write_text("\n".join(srt_lines), encoding="utf-8")

    rx, ry = (1080, 1920) if args.vertical else (1920, 1080)
    write_ass(groups, out_dir / "captions.ass", play_res_x=rx, play_res_y=ry)

    print(f"Done! Language={info.language} | Words={len(all_words)} | Groups={len(groups)}")
    print(f"Saved: {out_dir / 'transcript.json'}")
    print(f"Saved: {out_dir / 'captions.srt'}")
    print(f"Saved: {out_dir / 'captions.ass'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
