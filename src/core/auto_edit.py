#!/usr/bin/env python3
"""
One-Command Resumable Orchestrator — Open Video Studio
Chains the entire zero-token local pipeline with state tracking:
  1. merge       -> video_pipeline.py (natural sort 1 -> 2 -> 3)
  2. transcribe  -> local_transcribe.py (offline faster-whisper word timings)
  3. face_safe   -> face_safe_zones.py (OpenCV 5 YuNet face-free zones & eye-line)
  4. beat_sync   -> beat_sync.py (optional librosa BPM/beat grid when --music supplied)
  5. captions    -> captions_builder.py (2026 kinetic per-word HyperFrames HTML)
  6. audio_mix   -> sfx_mixer.py (sidechain-ducked music + foley SFX master)
  7. polish      -> local_polish.py (RNNoise + preset 3D LUT + grain + -14 LUFS)
  8. export_edl  -> export_otio.py (Kdenlive / DaVinci Resolve / Premiere .edl)

Usage:
  python scripts/auto_edit.py video_01 --preset industrial_mechanical
  python scripts/auto_edit.py video_01 --dry-run
  python scripts/auto_edit.py video_01 --from-step captions --music track.mp3
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PRESETS_DIR = ROOT / "presets"
STEPS = ["merge", "transcribe", "face_safe", "beat_sync", "captions", "audio_mix", "polish", "export_edl"]


def load_preset(preset_id: str) -> dict:
    p = PRESETS_DIR / f"{preset_id}.json"
    if not p.exists():
        raise FileNotFoundError(f"Unknown preset '{preset_id}' (checked {p})")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def run_step(name: str, cmd: list[str], dry_run: bool) -> None:
    print(f"\n==> [{name}] {' '.join(cmd)}")
    if dry_run:
        return
    subprocess.run(cmd, check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="One-command zero-token video editing pipeline")
    ap.add_argument("folder", help="Folder name inside 01_raw_uploads/ (e.g. video_01)")
    ap.add_argument("--preset", default="general_clean")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--music", default="", help="Optional background music track (MP3/WAV)")
    ap.add_argument("--keywords", default="", help="Comma-separated power words for kinetic captions")
    ap.add_argument("--from-step", default="merge", choices=STEPS)
    ap.add_argument("--dry-run", action="store_true", help="Print planned steps without running")
    args = ap.parse_args()

    preset = load_preset(args.preset)
    py = sys.executable
    analysis_dir = ROOT / "03_analysis_and_scripts" / args.folder
    merged = ROOT / "02_merged_rough_cuts" / f"{args.folder}_merged.mp4"
    transcript = analysis_dir / "transcript.json"
    safe_json = analysis_dir / "safe_zones.json"
    beats_json = analysis_dir / "beats.json"
    cap_html = analysis_dir / "captions-kinetic.html"
    cap_ass = analysis_dir / "captions.ass"
    audio_out = analysis_dir / "audio_master.wav"
    polished_out = ROOT / "06_previews" / f"{args.folder}_polished_preview.mp4"
    state_path = analysis_dir / "state.json"

    start_idx = STEPS.index(args.from_step)
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"folder": args.folder, "completed": []}
    lut_rel = preset.get("look_and_motion", {}).get("lut_file", "assets/luts/neutral_film_balance.cube")
    lut_abs = ROOT / lut_rel

    plan = [
        ("merge", [py, str(SRC / "media" / "video_pipeline.py"), args.folder, "--preset", args.preset, "--aspect", args.aspect]),
        ("transcribe", [py, str(SRC / "audio" / "local_transcribe.py"), str(merged), "--model", "small"] + (["--vertical"] if args.aspect == "9:16" else [])),
        ("face_safe", [py, str(SRC / "graphics" / "face_safe_zones.py"), "--video", str(merged), "--out", str(safe_json)]),
        ("beat_sync", [py, str(SRC / "audio" / "beat_sync.py"), "--audio", args.music, "--out", str(beats_json)] if args.music else None),
        ("captions", [py, str(SRC / "graphics" / "captions_builder.py"), "--transcript", str(transcript), "--out", str(cap_html)] + (["--keywords", args.keywords] if args.keywords else [])),
        ("audio_mix", [py, str(SRC / "audio" / "sfx_mixer.py"), "--voice", str(merged), "--music", args.music, "--duration", "60", "--out", str(audio_out)] if args.music else None),
        ("polish", [py, str(SRC / "media" / "local_polish.py"), str(merged), str(polished_out), "--lut", str(lut_abs)] + (["--ass", str(cap_ass)] if cap_ass.exists() or not args.dry_run else [])),
        ("export_edl", [py, str(SRC / "media" / "export_otio.py"), args.folder]),
    ]

    print(f"Open Video Studio — Orchestrator | folder={args.folder} | preset={args.preset} | lut={lut_rel}")
    for idx, (step_name, cmd) in enumerate(plan):
        if idx < start_idx:
            print(f"SKIP ({step_name} — before --from-step={args.from_step})")
            continue
        if cmd is None:
            print(f"SKIP ({step_name} — no --music provided)")
            continue
        run_step(step_name, cmd, args.dry_run)
        if not args.dry_run and step_name not in state["completed"]:
            state["completed"].append(step_name)
            save_state(state_path, state)

    print("\nAUTO_EDIT_PLAN_COMPLETE" if args.dry_run else f"\nAUTO_EDIT_DONE -> {polished_out}")


if __name__ == "__main__":
    main()
