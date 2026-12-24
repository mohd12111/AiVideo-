#!/usr/bin/env python3
"""
Open Video Studio — Unified Cross-Platform CLI Entrypoint.
Works identically in CMD, PowerShell, VS Code, Antigravity, Cursor, Git Bash, macOS & Linux.

Examples:
  python ovs.py doctor
  python ovs.py download
  python ovs.py edit video_01 --preset industrial_mechanical --aspect 9:16
  python ovs.py studio
  python ovs.py test
  python ovs.py hygiene
  python ovs.py captions --transcript path/to/transcript.json --out out.html
  python ovs.py face-safe --video input.mp4 --out safe_zones.json
  python ovs.py beats --audio music.mp3 --out beats.json
  python ovs.py edl video_01
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"

COMMANDS: dict[str, Path] = {
    "doctor":     SRC / "core" / "doctor.py",
    "download":   SRC / "core" / "download_assets.py",
    "edit":       SRC / "core" / "auto_edit.py",
    "merge":      SRC / "media" / "video_pipeline.py",
    "polish":     SRC / "media" / "local_polish.py",
    "cutout":     SRC / "media" / "local_cutout.py",
    "edl":        SRC / "media" / "export_otio.py",
    "transcribe": SRC / "audio" / "local_transcribe.py",
    "beats":      SRC / "audio" / "beat_sync.py",
    "mix":        SRC / "audio" / "sfx_mixer.py",
    "captions":   SRC / "graphics" / "captions_builder.py",
    "face-safe":  SRC / "graphics" / "face_safe_zones.py",
    "studio":     SRC / "studio" / "studio_app.py",
    "test":       ROOT / "tests" / "smoke_test.py",
    "hygiene":    ROOT / "tests" / "check_repo_hygiene.py",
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
        print("\nAvailable commands:")
        for name, target in COMMANDS.items():
            print(f"  {name:<12} -> {target.relative_to(ROOT).as_posix()}")
        return

    cmd_name = sys.argv[1]
    if cmd_name not in COMMANDS:
        print(f"Unknown command '{cmd_name}'. Run: python ovs.py --help", file=sys.stderr)
        sys.exit(2)

    py = pick_python()
    target = COMMANDS[cmd_name]
    res = subprocess.run([py, str(target), *sys.argv[2:]])
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
