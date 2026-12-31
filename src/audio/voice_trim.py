#!/usr/bin/env python3
"""Open Video Studio — Clean-Room Script-Grounded Voice Pre-Trimmer.

Original implementation (zero noncommercial third-party code):
- Detects dead air and over-long pauses via FFmpeg silencedetect
- Collapses excessive pauses while preserving natural breathing room
- Snaps all keep/cut boundaries to the target video FPS frame grid
- Emits a frame-aligned EDL JSON so talking-head video tracks stay in sync
- Optionally flags unscripted filler words for human review (never auto-deletes scripted words)

CLI:
  python ovs.py voice-trim --audio raw.wav --out clean.wav [--edl-out edl.json]
                           [--fps 30 --max-pause 0.45 --keep-pause 0.22 --noise-db -34]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

COMMON_FILLERS = {"uh", "um", "umm", "er", "erm", "ah", "hmm", "like"}


def parse_silencedetect_log(log_text: str, total_dur: float) -> list[tuple[float, float]]:
    """Parse FFmpeg silencedetect stderr into [(silence_start, silence_end), ...]."""
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", log_text)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", log_text)]
    silences: list[tuple[float, float]] = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else total_dur
        if e > s:
            silences.append((max(0.0, s), min(total_dur, e)))
    return silences


def _snap(t: float, fps: int) -> float:
    return round(round(t * fps) / fps, 4)


def compute_keep_segments(
    total_dur: float,
    silences: list[tuple[float, float]],
    max_pause: float = 0.45,
    keep_pause: float = 0.22,
    fps: int = 30,
) -> list[dict[str, float]]:
    """Return frame-snapped keep segments collapsing silences longer than max_pause."""
    if total_dur <= 0:
        return []
    pad = max(0.0, keep_pause / 2.0)
    cuts: list[tuple[float, float]] = []
    for s, e in sorted(silences):
        dur = e - s
        if dur <= max_pause:
            continue
        if s <= 0.05:
            cuts.append((0.0, max(0.0, e - pad)))
        elif e >= total_dur - 0.05:
            cuts.append((min(total_dur, s + pad), total_dur))
        else:
            cs, ce = s + pad, e - pad
            if ce > cs:
                cuts.append((cs, ce))

    keeps: list[dict[str, float]] = []
    cursor = 0.0
    for cs, ce in cuts:
        if cs > cursor:
            a, b = _snap(cursor, fps), _snap(cs, fps)
            if b > a:
                keeps.append({"start": a, "end": b, "dur": round(b - a, 4)})
        cursor = max(cursor, ce)
    if cursor < total_dur:
        a, b = _snap(cursor, fps), _snap(total_dur, fps)
        if b > a:
            keeps.append({"start": a, "end": b, "dur": round(b - a, 4)})
    return keeps


def flag_unscripted_fillers(script_text: str, asr_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flag filler words that do NOT appear in the ground-truth script (review-only)."""
    script_tokens = set(re.findall(r"[a-zA-Z']+", script_text.lower()))
    flagged: list[dict[str, Any]] = []
    for w in asr_words:
        tok = re.sub(r"[^a-zA-Z']", "", str(w.get("word") or "")).lower()
        if tok in COMMON_FILLERS and tok not in script_tokens:
            flagged.append({
                "word": tok,
                "start": float(w.get("start", 0.0)),
                "end": float(w.get("end", 0.0)),
                "reason": "unscripted_filler",
            })
    return flagged


def probe_duration(audio_path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def trim_voice(
    audio_path: Path,
    out_path: Path,
    edl_out: Path | None = None,
    noise_db: float = -34.0,
    max_pause: float = 0.45,
    keep_pause: float = 0.22,
    fps: int = 30,
    script_path: Path | None = None,
    asr_json_path: Path | None = None,
) -> dict[str, Any]:
    total_dur = probe_duration(audio_path)
    det = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(audio_path),
        "-af", f"silencedetect=noise={noise_db}dB:d={max_pause}",
        "-f", "null", "-",
    ], capture_output=True, text=True)
    silences = parse_silencedetect_log(det.stderr, total_dur)
    keeps = compute_keep_segments(total_dur, silences, max_pause=max_pause, keep_pause=keep_pause, fps=fps)
    if not keeps:
        keeps = [{"start": 0.0, "end": round(total_dur, 4), "dur": round(total_dur, 4)}]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    parts = [f"[0:a]atrim=start={k['start']:.4f}:end={k['end']:.4f},asetpts=PTS-STARTPTS[a{i}]" for i, k in enumerate(keeps)]
    concat_in = "".join(f"[a{i}]" for i in range(len(keeps)))
    fc = ";".join(parts) + f";{concat_in}concat=n={len(keeps)}:v=0:a=1[out]"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(audio_path), "-filter_complex", fc, "-map", "[out]",
        str(out_path),
    ], check=True)

    trimmed_dur = probe_duration(out_path)
    flagged: list[dict[str, Any]] = []
    if script_path and script_path.exists() and asr_json_path and asr_json_path.exists():
        raw_asr = json.loads(asr_json_path.read_text(encoding="utf-8"))
        words = raw_asr if isinstance(raw_asr, list) else (raw_asr.get("words") or [])
        flagged = flag_unscripted_fillers(script_path.read_text(encoding="utf-8"), words)

    edl = {
        "source": str(audio_path),
        "output": str(out_path),
        "fps": fps,
        "source_dur_sec": round(total_dur, 3),
        "trimmed_dur_sec": round(trimmed_dur, 3),
        "saved_sec": round(max(0.0, total_dur - trimmed_dur), 3),
        "keep_segments": keeps,
        "flagged_fillers_review_only": flagged,
    }
    if edl_out is not None:
        edl_out.parent.mkdir(parents=True, exist_ok=True)
        edl_out.write_text(json.dumps(edl, indent=2), encoding="utf-8")
    return edl


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean-room script-grounded voice pre-trimmer")
    ap.add_argument("--audio", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--edl-out", type=Path, default=None)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--noise-db", type=float, default=-34.0)
    ap.add_argument("--max-pause", type=float, default=0.45)
    ap.add_argument("--keep-pause", type=float, default=0.22)
    ap.add_argument("--script", type=Path, default=None)
    ap.add_argument("--asr-json", type=Path, default=None)
    args = ap.parse_args()
    res = trim_voice(
        audio_path=args.audio, out_path=args.out, edl_out=args.edl_out,
        noise_db=args.noise_db, max_pause=args.max_pause, keep_pause=args.keep_pause,
        fps=args.fps, script_path=args.script, asr_json_path=args.asr_json,
    )
    print(f"VOICE_TRIM_OK: {res['output']} ({res['source_dur_sec']:.2f}s -> {res['trimmed_dur_sec']:.2f}s, saved {res['saved_sec']:.2f}s, {len(res['keep_segments'])} keeps)")


if __name__ == "__main__":
    main()
