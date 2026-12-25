#!/usr/bin/env python3
"""
One-Command Resumable Orchestrator — Open Video Studio (v3.3.0)
Chains the entire zero-token local pipeline inside clients/<client>/:
  1. merge       -> video_pipeline.py (natural sort 1 -> 2 -> 3, native/4K, native FPS, zero default grain)
  2. transcribe  -> local_transcribe.py (optional offline faster-whisper word timings)
  3. face_safe   -> face_safe_zones.py (OpenCV 5 YuNet face-free zones & eye-line)
  4. beat_sync   -> beat_sync.py (optional librosa BPM/beat grid when --music supplied)
  5. captions    -> captions_builder.py (2026 kinetic per-word HyperFrames HTML)
  6. audio_mix   -> sfx_mixer.py (sidechain-ducked music + foley SFX master)
  7. polish      -> local_polish.py (RNNoise + preset 3D LUT + gentle CAS clarity + -14 LUFS)
  8. export_edl  -> export_otio.py (Kdenlive / DaVinci Resolve / Premiere .edl)

Usage:
  python ovs.py edit promo_01 --client acme_cafe --preset food_beverage
  python ovs.py edit acme_cafe/promo_01 --clarity 0.16 --dry-run
  python ovs.py edit clients/acme_cafe/01_raw_uploads/promo_01 --from-step polish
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
sys.path.insert(0, str(SRC / "core"))
from paths import resolve_project  # noqa: E402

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
    ap = argparse.ArgumentParser(description="One-command zero-token video editing pipeline (clients/ layout)")
    ap.add_argument("folder", help="Project name, '<client>/<project>', or full folder path")
    ap.add_argument("--client", default="", help="Client slug inside clients/")
    ap.add_argument("--preset", default="general_clean")
    ap.add_argument("--aspect", default="auto", choices=["auto", "9:16", "16:9", "1:1", "4:5"])
    ap.add_argument("--clarity", type=float, default=0.14, help="Gentle CAS clarity strength 0.0..0.6 (default: 0.14)")
    ap.add_argument("--caption-style", default="auto", help="Caption style or 'auto' (reads edit_plan.json / editorial_frameless)")
    ap.add_argument("--music", default="", help="Optional background music track (MP3/WAV)")
    ap.add_argument("--voice-preset", default="auto", help="natural|broadcast_warm|phone_rescue|loud_clear|auto")
    ap.add_argument("--duck-preset", default="auto", help="balanced|voice_first|subtle|off|auto")
    ap.add_argument("--music-gap-db", type=float, default=18.0, help="Target dB music sits below actor voice")
    ap.add_argument("--voice-gain-db", type=float, default=0.0, help="Manual actor voice gain adjustment (dB)")
    ap.add_argument("--auto-plan", action="store_true", help="Run built-in understand + script-plan first")
    ap.add_argument("--keywords", default="", help="Comma-separated power words for kinetic captions")
    ap.add_argument("--allow-upscale", action="store_true", help="Allow enlarging sub-target source clips")
    ap.add_argument("--from-step", default="merge", choices=STEPS)
    ap.add_argument("--dry-run", action="store_true", help="Print planned steps without running")
    args = ap.parse_args()

    preset = load_preset(args.preset)
    proj = resolve_project(args.folder, client=args.client or None, must_exist=not args.dry_run)
    if not args.dry_run:
        proj.ensure()

    py = sys.executable
    analysis_dir = proj.analysis_dir
    merged = proj.merged_video
    transcript = analysis_dir / "transcript.json"
    safe_json = analysis_dir / "safe_zones.json"
    beats_json = analysis_dir / "beats.json"
    cap_html = analysis_dir / "captions-kinetic.html"
    cap_ass = analysis_dir / "captions.ass"
    audio_out = analysis_dir / "audio_master.wav"
    polished_out = proj.polished_video
    state_path = analysis_dir / "state.json"

    start_idx = STEPS.index(args.from_step)
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"client": proj.client, "project": proj.project, "completed": []}
    lut_rel = preset.get("look_and_motion", {}).get("lut_file", "assets/luts/neutral_film_balance.cube")
    lut_abs = ROOT / lut_rel

    # Resolve built-in intelligence recommendations (edit_plan.json / content_intel.json)
    plan_rec: dict = {}
    for cand in (analysis_dir / "edit_plan.json", analysis_dir / "content_intel.json"):
        if cand.exists():
            try:
                plan_rec = json.loads(cand.read_text(encoding="utf-8")).get("recommended_plan", {})
                break
            except Exception:
                pass

    cap_style = plan_rec.get("caption_style", "editorial_frameless") if args.caption_style == "auto" else args.caption_style
    voice_preset = plan_rec.get("voice_preset", "natural") if args.voice_preset == "auto" else args.voice_preset
    duck_preset = plan_rec.get("duck_preset", "balanced") if args.duck_preset == "auto" else args.duck_preset
    cap_res = "4k" if args.aspect in ("auto", "9:16", "16:9", "1:1") else "1080p"
    cap_aspect = "9:16" if args.aspect in ("auto", "4:5") else args.aspect

    if args.auto_plan and not args.dry_run:
        run_step("understand", [py, str(SRC / "core" / "content_intel.py"), str(proj.raw_dir), "--client", proj.client], False)

    merge_cmd = [py, str(SRC / "media" / "video_pipeline.py"), str(proj.raw_dir), "--client", proj.client, "--preset", args.preset, "--aspect", args.aspect]
    if args.allow_upscale:
        merge_cmd.append("--allow-upscale")

    plan = [
        ("merge", merge_cmd),
        ("transcribe", [py, str(SRC / "audio" / "local_transcribe.py"), str(merged), "--out-dir", str(analysis_dir), "--model", "small"] + (["--vertical"] if cap_aspect == "9:16" else [])),
        ("face_safe", [py, str(SRC / "graphics" / "face_safe_zones.py"), "--video", str(merged), "--out", str(safe_json)]),
        ("beat_sync", [py, str(SRC / "audio" / "beat_sync.py"), "--audio", args.music, "--out", str(beats_json)] if args.music else None),
        ("captions", [py, str(SRC / "graphics" / "captions_builder.py"), "--transcript", str(transcript), "--out", str(cap_html), "--ass-out", str(cap_ass), "--style", cap_style, "--res", cap_res, "--aspect", cap_aspect, "--safe-zones", str(safe_json)] + (["--keywords", args.keywords] if args.keywords else [])),
        ("audio_mix", [py, str(SRC / "audio" / "cinema_audio.py"), "--voice", str(merged), "--music", args.music, "--voice-preset", voice_preset, "--duck-preset", duck_preset, "--music-gap-db", str(args.music_gap_db), "--voice-gain-db", str(args.voice_gain_db), "--out", str(audio_out)] if args.music else None),
        ("polish", [py, str(SRC / "media" / "local_polish.py"), str(merged), str(polished_out), "--lut", str(lut_abs), "--clarity", str(args.clarity)] + (["--ass", str(cap_ass)] if cap_ass.exists() else [])),
        ("export_edl", [py, str(SRC / "media" / "export_otio.py"), str(analysis_dir / "analysis_report.json")]),
    ]

    print(f"Open Video Studio — Orchestrator | client={proj.client} | project={proj.project} | cap={cap_style} | voice={voice_preset} | duck={duck_preset} | clarity={args.clarity}")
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
