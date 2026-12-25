#!/usr/bin/env python3
"""
Auto Silence & Filler-Word ("um / uh / aaa") Trimmer (zero AI tokens, 100% local).
Uses FFmpeg silencedetect (zero extra deps!) to find dead pauses + optional faster-whisper
transcript.json to flag/cut filler words cleanly while preserving native 4K & FPS!

Usage:
  python ovs.py trim-silence --input talk.mp4 --out tight.mp4
  python ovs.py trim-silence --input talk.mp4 --transcript transcript.json --out tight.mp4
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

FILLER_WORDS = {"um", "umm", "uh", "uhh", "er", "ah", "aaa", "hmm", "erm"}


def _probe_dur(path: Path) -> float:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def _detect_silences(path: Path, noise_db: float = -34.0, min_pause: float = 0.65) -> list[tuple[float, float]]:
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(path),
        "-af", f"silencedetect=noise={noise_db:.1f}dB:d={min_pause:.2f}", "-f", "null", "-",
    ], capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", r.stderr)]
    dur = _probe_dur(path)
    out = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else dur
        # Keep natural micro-breath padding (0.12s each side) so speech never clips!
        if e - s > 0.30:
            out.append((s + 0.12, max(s + 0.12, e - 0.12)))
    return out


def _detect_fillers(transcript_path: Path | None) -> list[tuple[float, float]]:
    if not transcript_path or not transcript_path.exists():
        return []
    data = json.loads(transcript_path.read_text(encoding="utf-8-sig"))
    cuts = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            tok = re.sub(r"[^\w']", "", str(w.get("word", ""))).lower()
            if tok in FILLER_WORDS:
                cuts.append((float(w["start"]), float(w["end"])))
    return cuts


def _merge_cuts(cuts: list[tuple[float, float]], dur: float) -> list[tuple[float, float]]:
    if not cuts:
        return []
    cuts = sorted((max(0.0, s), min(dur, e)) for s, e in cuts if e > s + 0.05)
    merged = [cuts[0]]
    for s, e in cuts[1:]:
        ps, pe = merged[-1]
        if s <= pe + 0.08:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def _invert_keep(cuts: list[tuple[float, float]], dur: float) -> list[tuple[float, float]]:
    keep = []
    cur = 0.0
    for s, e in cuts:
        if s - cur >= 0.18:
            keep.append((cur, s))
        cur = max(cur, e)
    if dur - cur >= 0.18:
        keep.append((cur, dur))
    return keep


def trim_video(src: Path, out: Path, noise_db: float = -34.0, min_pause: float = 0.65, transcript: Path | None = None) -> dict:
    dur = _probe_dur(src)
    cuts = _merge_cuts(_detect_silences(src, noise_db, min_pause) + _detect_fillers(transcript), dur)
    keep = _invert_keep(cuts, dur)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cuts or not keep:
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-c", "copy", str(out)], check=True)
        print(f"TRIM_SILENCE_OK: 0 cuts needed (kept {dur:.2f}s) -> {out}")
        return {"original_sec": round(dur, 2), "trimmed_sec": round(dur, 2), "cuts": 0}

    with tempfile.TemporaryDirectory(prefix="ovs_trim_") as td:
        parts = []
        for i, (s, e) in enumerate(keep):
            p = Path(td) / f"k_{i:03d}.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{s:.3f}", "-to", f"{e:.3f}", "-i", str(src),
                "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
                str(p),
            ], check=True)
            parts.append(p)
        lst = Path(td) / "keep.txt"
        lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out),
        ], check=True)

    new_dur = _probe_dur(out)
    print(f"TRIM_SILENCE_OK: {len(cuts)} cut(s), {dur:.2f}s -> {new_dur:.2f}s (saved {dur-new_dur:.2f}s) -> {out}")
    return {"original_sec": round(dur, 2), "trimmed_sec": round(new_dur, 2), "saved_sec": round(dur - new_dur, 2), "cuts": len(cuts)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Auto-cut dead silence and optional filler words (um/uh/aaa).")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--noise-db", type=float, default=-34.0)
    ap.add_argument("--min-pause", type=float, default=0.65)
    ap.add_argument("--transcript", default="", help="Optional faster-whisper transcript.json to also cut 'um/uh'")
    args = ap.parse_args()
    trim_video(Path(args.input), Path(args.out), args.noise_db, args.min_pause, Path(args.transcript) if args.transcript else None)


if __name__ == "__main__":
    main()
