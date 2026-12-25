#!/usr/bin/env python3
"""
Open Video Studio v2.0 — Unified Cross-Platform CLI Entrypoint.
Works identically in CMD, PowerShell, VS Code, Antigravity, Cursor, Git Bash, macOS & Linux.

Core:
  python ovs.py doctor          # Tools, GPU profile, FFmpeg filters & CC0 assets
  python ovs.py download        # Auto-fetch CC0 models & 2K studio HDRIs
  python ovs.py studio          # Launch local Web Studio v2 (Film + Ads modes)
  python ovs.py test            # Compile check + synthetic smoke + multi-format ad test
  python ovs.py hygiene         # Privacy, binary, secret & path-leak scan

Film & Movie Pipeline:
  python ovs.py edit <folder> [--preset ...] [--aspect 9:16|16:9|1:1]
  python ovs.py color-match --ref a.mp4 --src b.mp4 --out b_matched.mp4
  python ovs.py film-look --input in.mp4 --out out.mp4 --lut assets/luts/teal_orange_cinema.cube
  python ovs.py scopes --input in.mp4 --at 2.0 --out scopes.png
  python ovs.py speed-ramp --input in.mp4 --out out.mp4 --slow-factor 1.8
  python ovs.py transition --a a.mp4 --b b.mp4 --type whip_left --out joined.mp4
  python ovs.py cinema-mix --voice v.wav --music m.mp3 --duration 30 --target cinema --out out.wav
  python ovs.py parallax --bg bg.jpg --fg cut.png --title "PRECISION" --out scene.html
  python ovs.py audit-source input.mp4 [--target-res 4k --target-fps 60]
  python ovs.py trace-quality --raw raw.mp4 --merged merged.mp4 --final final.mp4 [--compare check.png]
  python ovs.py actor-restore --input in.mp4 --out restored.mp4 [--target-res 4k] [--compare face.png]
  python ovs.py understand <project> [--client <slug>]
  python ovs.py script-plan <project> [--client <slug>] [--script script.txt]
  python ovs.py element --type chapter_pill --title "INTRO" --out el.html
  python ovs.py animate --input in.mp4 --out moved.mp4 --fx slow_push
  python ovs.py story-edit <project> [--client <slug>] [--style auto]
  python ovs.py direct "Make this look like a Netflix documentary."
  python ovs.py camera-op --input in.mp4 --out out.mp4 --mode auto
  python ovs.py cine-score --video in.mp4 --out-dir cine_qa
  python ovs.py audio-repair --input in.mp4 --out clean.mp4
  python ovs.py trim-silence --input in.mp4 --out tight.mp4
  python ovs.py learn record|show|updates ...
  python ovs.py preview-styles --video clip.mp4 --client <slug> --out STYLE_GALLERY.png
  python ovs.py qa --video final.mp4 --out-dir qa [--ref source.mp4]

Universal Business Ads Engine:
  python ovs.py ad-analyze <campaign> [--cutouts]
  python ovs.py ad-make <campaign> [--blueprint product_showcase_offer] [--formats 9:16,1:1,16:9] [--variants 2]

Paid Client Agency Suite (v3.0):
  python ovs.py client init|list|show ...
  python ovs.py proxy --input raw_4k.mp4 --out proxy_720p.mp4
  python ovs.py draft-review --input master.mp4 --out draft.mp4
  python ovs.py safezone --video final_9x16.mp4 --out SAFEZONE_PROOF.png
  python ovs.py thumbnail --video final.mp4 --title "HEADLINE" --out-dir thumbs
  python ovs.py revisions add|list|done <project> ...
  python ovs.py license-manifest --client "Acme" --project "Launch" --out LICENSE_MANIFEST.txt
  python ovs.py deliver --client "Acme" --project "Promo_01" --video final.mp4 --title "LAUNCH"

Building Blocks:
  merge | polish | cutout | edl | transcribe | beats | mix | captions | face-safe
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"

COMMANDS: dict[str, Path] = {
    # Core & QA
    "doctor":        SRC / "core" / "doctor.py",
    "download":      SRC / "core" / "download_assets.py",
    "edit":          SRC / "core" / "auto_edit.py",
    "qa":               SRC / "core" / "qa_report.py",
    "audit-source":     SRC / "core" / "source_audit.py",
    "trace-quality":    SRC / "core" / "quality_trace.py",
    "understand":       SRC / "core" / "content_intel.py",
    "script-plan":      SRC / "core" / "script_intel.py",
    "story-edit":       SRC / "core" / "story_editor.py",
    "direct":           SRC / "core" / "director.py",
    "cine-score":       SRC / "core" / "cinematography_qa.py",
    "learn":            SRC / "core" / "self_learn.py",
    "vmaf":             SRC / "core" / "quality_score.py",
    "studio":        SRC / "studio" / "studio_app.py",
    "test":          ROOT / "tests" / "smoke_test.py",
    "hygiene":       ROOT / "tests" / "check_repo_hygiene.py",
    # Media & Movie Color/Motion/Mastering
    "merge":         SRC / "media" / "video_pipeline.py",
    "export-master": SRC / "media" / "master_export.py",
    "actor-restore": SRC / "media" / "actor_restore.py",
    "color-match":   SRC / "media" / "color_match.py",
    "film-look":   SRC / "media" / "film_emulation.py",
    "scopes":      SRC / "media" / "scopes_qc.py",
    "speed-ramp":  SRC / "media" / "speed_ramp.py",
    "animate":     SRC / "media" / "motion_fx.py",
    "camera-op":   SRC / "media" / "camera_operator.py",
    "transition":  SRC / "media" / "cinema_transitions.py",
    "polish":      SRC / "media" / "local_polish.py",
    "cutout":      SRC / "media" / "local_cutout.py",
    "edl":         SRC / "media" / "export_otio.py",
    # Audio & Sound Design
    "transcribe":  SRC / "audio" / "local_transcribe.py",
    "beats":       SRC / "audio" / "beat_sync.py",
    "mix":         SRC / "audio" / "sfx_mixer.py",
    "cinema-mix":  SRC / "audio" / "cinema_audio.py",
    "audio-repair": SRC / "audio" / "audio_repair.py",
    "trim-silence": SRC / "audio" / "trim_silence.py",
    # Graphics & Depth
    "captions":    SRC / "graphics" / "captions_builder.py",
    "element":     SRC / "graphics" / "element_builder.py",
    "preview-styles": SRC / "graphics" / "style_gallery.py",
    "face-safe":   SRC / "graphics" / "face_safe_zones.py",
    "parallax":    SRC / "graphics" / "parallax_depth.py",
    # Universal Converting Ads Engine
    "ad-analyze":       SRC / "ads" / "ad_analyzer.py",
    "ad-make":          SRC / "ads" / "ad_builder.py",
    # Paid Client Agency Suite (v3.0)
    "client":           SRC / "agency" / "brand_kit.py",
    "draft-review":     SRC / "agency" / "review_draft.py",
    "safezone":         SRC / "agency" / "safezone_proof.py",
    "thumbnail":        SRC / "agency" / "thumbnail_maker.py",
    "revisions":        SRC / "agency" / "revision_log.py",
    "license-manifest": SRC / "agency" / "license_manifest.py",
    "project-sheet":    SRC / "agency" / "project_sheet.py",
    "deliver":          SRC / "agency" / "delivery_pack.py",
    "proxy":            SRC / "media" / "proxy_gen.py",
}


def pick_python() -> str:
    win_py = ROOT / ".venv" / "Scripts" / "python.exe"
    unix_py = ROOT / ".venv" / "bin" / "python"
    if win_py.exists():
        return str(win_py)
    if unix_py.exists():
        return str(unix_py)
    return sys.executable


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__.strip())
        print(f"\nAll {len(COMMANDS)} commands:")
        for name, target in COMMANDS.items():
            print(f"  {name:<12} -> {target.relative_to(ROOT).as_posix()}")
        return

    cmd_name = sys.argv[1]
    if cmd_name not in COMMANDS:
        print(f"Unknown command '{cmd_name}'. Run: python ovs.py --help", file=sys.stderr)
        sys.exit(2)

    py = pick_python()
    res = subprocess.run([py, str(COMMANDS[cmd_name]), *sys.argv[2:]])
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
