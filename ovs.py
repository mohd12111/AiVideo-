#!/usr/bin/env python3
"""
Open Video Studio v8.0 — Agent-First & CLI-First Video Engine.
Zero browser UI, zero web server — designed to run directly inside Antigravity,
VS Code, Claude Code, Cursor, PowerShell, CMD, macOS & Linux.

Primary Agent-First Entries:
  python ovs.py plan --video raw.mp4 --prompt "Custom motion edit"       # PLAN-FIRST: understand, storyboard & edit plan!
  python ovs.py auto-edit --video raw.mp4 --prompt "Custom motion edit"  # CHECK -> AUTO-PICK BEST STYLE -> STORYBOARD -> MAKE!
  python ovs.py plan --approve <pre_edit_plan.json>                       # Approve plan before rendering
  python ovs.py blueprint --video raw.mp4 --plan <pre_edit_plan.json>     # EXPERT MODE (Unlimited HTML/SVG/GSAP!)
  python ovs.py studio-render --project <studio_dir> --mode preview|final # Check, 4K render, version & QA sheet
  python ovs.py produce --video raw.mp4 --plan <pre_edit_plan.json>       # Fast rough-cut mode (FFmpeg + ASS)
                        [--plan-first] [--caption auto|hormozi_pop|...] [--placement auto|behind_actor|...]
                        [--camera auto|snap_hook_zoom|...] [--tx auto|whip_left|...] [--json]

Expert Human-Editor & De-AI Suite (v8.3–v8.5):
  taste | cut-plan | track | assemble | retention | revise | series-plan | review-html
  sound-plan | voice-polish | bilingual | motion-blocks | action-snap | multi-export | publish-pack
  finish-qc | ai-tell-check

Core & QA:
  python ovs.py doctor          # Tools, GPU profile, FFmpeg filters & CC0 assets
  python ovs.py download        # Auto-fetch CC0 models & 2K studio HDRIs
  python ovs.py style-learn <client_slug>   # Extract color, pacing, captions, camera, LUFS & BPM
  python ovs.py presets         # Print captions, types, placements, cameras, focus, animations, broll & transitions
  python ovs.py stock status|set-key|fetch  # Commercial-safe stock videos/photos (Coverr, Wikimedia, NASA, Openverse, Unsplash)
  python ovs.py toolchain       # Probe all 20 installed local CLI/Python tools & models
  python ovs.py audit-source input.mp4 [--target-res 4k --target-fps 60]
  python ovs.py trace-quality --raw raw.mp4 --merged merged.mp4 --final final.mp4
  python ovs.py cine-score --video in.mp4 --out-dir cine_qa
  python ovs.py qa --video final.mp4 --out-dir qa [--ref source.mp4]
  python ovs.py test | hygiene

Media, Audio & Spatial Graphics:
  merge | export-master | actor-restore | color-match | film-look | scopes | speed-ramp
  animate | camera-op | transition | polish | cutout | edl | proxy
  transcribe | beats | mix | cinema-mix | audio-repair | trim-silence
  captions | spatial-captions | element | preview-styles | face-safe | parallax

Ads & Agency:
  ad-analyze | ad-make | client | draft-review | safezone | thumbnail
  revisions | license-manifest | project-sheet | deliver
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"

COMMANDS: dict[str, Path] = {
    # Primary Agent-First Pipeline
    "plan":             SRC / "planning" / "edit_planner.py",
    "auto-edit":        SRC / "planning" / "edit_planner.py",
    "blueprint":        SRC / "core" / "bespoke_director.py",
    "studio-render":    SRC / "core" / "bespoke_director.py",
    "shot-render":      SRC / "core" / "shot_renderer.py",
    "produce":          SRC / "core" / "produce.py",
    # Planning & Editorial Intelligence (v8.2–v8.5)
    "taste":            SRC / "planning" / "taste_memory.py",
    "cut-plan":         SRC / "planning" / "editorial_cuts.py",
    "story-review":     SRC / "planning" / "story_review.py",
    "track":            SRC / "planning" / "smart_tracker.py",
    "assemble":         SRC / "planning" / "shoot_assembler.py",
    "retention":        SRC / "planning" / "retention_editor.py",
    "revise":           SRC / "planning" / "revision_patcher.py",
    "series-plan":      SRC / "planning" / "series_planner.py",
    "review-html":      SRC / "planning" / "review_html.py",
    # Quality & Human-Realism (v8.3–v8.5)
    "finish-qc":        SRC / "qc" / "finishing_qc.py",
    "ai-tell-check":    SRC / "qc" / "human_realism.py",
    "action-snap":      SRC / "qc" / "action_cut_snapper.py",
    # Audio, Motion, Multi-Export, Publish, Dashboard & Quotation (v8.3–v8.6)
    "sound-plan":       SRC / "audio" / "sound_designer.py",
    "voice-polish":     SRC / "audio" / "voice_polish.py",
    "voice-trim":       SRC / "audio" / "voice_trim.py",
    "bilingual":        SRC / "graphics" / "bilingual_captions.py",
    "motion-blocks":    SRC / "graphics" / "motion_blocks.py",
    "shots":            SRC / "graphics" / "shot_recipes.py",
    "web-capture":      SRC / "media" / "web_capture.py",
    "multi-export":     SRC / "media" / "multi_export.py",
    "publish-pack":     SRC / "agency" / "publish_pack.py",
    "quote":            SRC / "agency" / "quotation_maker.py",
    "dashboard":        SRC / "dashboard" / "server.py",
    "desktop":          SRC / "desktop" / "app.py",
    "wizard":           SRC / "desktop" / "app.py",
    "build-desktop":    SRC / "desktop" / "packager.py",
    # Core, Style & QA
    "doctor":           SRC / "core" / "doctor.py",
    "download":         SRC / "core" / "download_assets.py",
    "edit":             SRC / "core" / "auto_edit.py",
    "style-learn":      SRC / "core" / "style_learner.py",
    "stock":            SRC / "core" / "stock_media.py",
    "qa":               SRC / "core" / "qa_report.py",
    "audit-source":     SRC / "core" / "source_audit.py",
    "trace-quality":    SRC / "core" / "quality_trace.py",
    "understand":       SRC / "core" / "content_intel.py",
    "goal-analyze":     SRC / "core" / "goal_intel.py",
    "script-plan":      SRC / "core" / "script_intel.py",
    "story-edit":       SRC / "core" / "story_editor.py",
    "direct":           SRC / "core" / "director.py",
    "cine-score":       SRC / "core" / "cinematography_qa.py",
    "learn":            SRC / "core" / "self_learn.py",
    "vmaf":             SRC / "core" / "quality_score.py",
    "test":             ROOT / "tests" / "smoke_test.py",
    "hygiene":          ROOT / "tests" / "check_repo_hygiene.py",
    # Media & Movie Color/Motion/Mastering
    "merge":            SRC / "media" / "video_pipeline.py",
    "export-master":    SRC / "media" / "master_export.py",
    "actor-restore":    SRC / "media" / "actor_restore.py",
    "color-match":      SRC / "media" / "color_match.py",
    "film-look":        SRC / "media" / "film_emulation.py",
    "relight":          SRC / "media" / "lighting_fx.py",
    "depth-focus":      SRC / "media" / "depth_focus.py",
    "scopes":           SRC / "media" / "scopes_qc.py",
    "speed-ramp":       SRC / "media" / "speed_ramp.py",
    "animate":          SRC / "media" / "motion_fx.py",
    "camera-op":        SRC / "media" / "camera_operator.py",
    "transition":       SRC / "media" / "cinema_transitions.py",
    "polish":           SRC / "media" / "local_polish.py",
    "cutout":           SRC / "media" / "local_cutout.py",
    "edl":              SRC / "media" / "export_otio.py",
    "proxy":            SRC / "media" / "proxy_gen.py",
    # Audio & Sound Design
    "transcribe":       SRC / "audio" / "local_transcribe.py",
    "beats":            SRC / "audio" / "beat_sync.py",
    "mix":              SRC / "audio" / "sfx_mixer.py",
    "cinema-mix":       SRC / "audio" / "cinema_audio.py",
    "audio-repair":     SRC / "audio" / "audio_repair.py",
    "trim-silence":     SRC / "audio" / "trim_silence.py",
    # Graphics, Spatial & Depth
    "captions":         SRC / "graphics" / "captions_builder.py",
    "spatial-captions": SRC / "graphics" / "spatial_captions.py",
    "element":          SRC / "graphics" / "element_builder.py",
    "preview-styles":   SRC / "graphics" / "style_gallery.py",
    "face-safe":        SRC / "graphics" / "face_safe_zones.py",
    "parallax":         SRC / "graphics" / "parallax_depth.py",
    # Universal Converting Ads Engine
    "ad-analyze":       SRC / "ads" / "ad_analyzer.py",
    "ad-make":          SRC / "ads" / "ad_builder.py",
    # Paid Client Agency Suite
    "client":           SRC / "agency" / "brand_kit.py",
    "draft-review":     SRC / "agency" / "review_draft.py",
    "safezone":         SRC / "agency" / "safezone_proof.py",
    "thumbnail":        SRC / "agency" / "thumbnail_maker.py",
    "revisions":        SRC / "agency" / "revision_log.py",
    "license-manifest": SRC / "agency" / "license_manifest.py",
    "project-sheet":    SRC / "agency" / "project_sheet.py",
    "deliver":          SRC / "agency" / "delivery_pack.py",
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
        print(f"\nAll {len(COMMANDS)} CLI commands (+ presets, toolchain):")
        for name, target in COMMANDS.items():
            print(f"  {name:<17} -> {target.relative_to(ROOT).as_posix()}")
        return

    cmd_name = sys.argv[1]
    if cmd_name == "presets":
        sys.path.insert(0, str(SRC / "core"))
        import creative_presets
        print(json.dumps(creative_presets.get_public_presets(), indent=2))
        return
    if cmd_name == "toolchain":
        sys.path.insert(0, str(SRC / "core"))
        import toolchain_runner
        print(json.dumps(toolchain_runner.probe_toolchain(), indent=2))
        return
    if cmd_name not in COMMANDS:
        print(f"Unknown command '{cmd_name}'. Run: python ovs.py --help", file=sys.stderr)
        sys.exit(2)

    py = pick_python()
    extra_args = sys.argv[2:]
    if cmd_name == "blueprint":
        extra_args = ["create", *extra_args]
    elif cmd_name == "studio-render":
        extra_args = ["render", *extra_args]
    elif cmd_name == "wizard" and "--wizard" not in extra_args:
        extra_args = ["--wizard", *extra_args]
    elif cmd_name == "auto-edit" and "--auto-render" not in extra_args:
        extra_args = ["--auto-render", *extra_args]
    if cmd_name in ("desktop", "wizard") and sys.platform == "win32":
        pyw = Path(py).with_name("pythonw.exe")
        if pyw.exists():
            py = str(pyw)
        subprocess.Popen(
            [py, str(COMMANDS[cmd_name]), *extra_args],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    res = subprocess.run([py, str(COMMANDS[cmd_name]), *extra_args])
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
