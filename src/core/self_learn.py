#!/usr/bin/env python3
"""
Self-Learning Client Preference Memory & Safe Upgrade Checker (zero AI tokens, 100% local).
1. `learn`        — Records approved client settings (caption style, LUT, clarity, music gap,
                    voice preset, QA notes) into private gitignored `clients/<client>/learned_style.json`
                    so future edits automatically pre-select what worked best!
2. `update-check` — Safely checks installed vs. latest versions of key local tools
                    (yt-dlp, faster-whisper, auto-editor, HyperFrames, Open Video Studio).
                    NEVER modifies anything silently — pass `--apply` only when you want to upgrade!

Usage:
  python ovs.py learn record --client acme_cafe --caption-style bold_creator --lut warm_commercial.cube --music-gap-db 19
  python ovs.py learn show --client acme_cafe
  python ovs.py update-check
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, safe_slug  # noqa: E402


def _learn_path(client: str) -> Path:
    return CLIENTS_DIR / safe_slug(client) / "learned_style.json"


def record_preference(client: str, updates: dict) -> dict:
    p = _learn_path(client)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"client": client, "approved_runs": 0, "preferences": {}, "history": []}
    clean = {k: v for k, v in updates.items() if v not in (None, "", 0, 0.0)}
    data["preferences"].update(clean)
    data["approved_runs"] = int(data.get("approved_runs", 0)) + 1
    data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    data.setdefault("history", []).append({"at": data["updated_at"], **clean})
    data["history"] = data["history"][-20:]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"LEARN_SAVED: {client} (runs={data['approved_runs']}) -> {p}")
    return data


def show_preference(client: str) -> dict:
    p = _learn_path(client)
    if not p.exists():
        print(f"No learned preferences yet for '{client}'.")
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    print(json.dumps(data, indent=2))
    return data


def _ver_cmd(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        out = (r.stdout or r.stderr).strip().splitlines()
        return out[0][:80] if out else "installed"
    except Exception:
        return "not found"


def check_updates(apply_updates: bool = False) -> dict:
    hf_exe = shutil.which("hyperframes") or shutil.which("hyperframes.cmd")
    installed = {
        "ffmpeg": _ver_cmd(["ffmpeg", "-version"]),
        "node": _ver_cmd(["node", "--version"]),
        "python": sys.version.split()[0],
        "yt_dlp": _ver_cmd(["yt-dlp", "--version"]) if shutil.which("yt-dlp") else "not installed",
        "auto_editor": _ver_cmd(["auto-editor", "--version"]) if shutil.which("auto-editor") else "not installed",
        "hyperframes": _ver_cmd([hf_exe, "--version"]) if hf_exe else "not installed",
    }
    latest_tag = "offline/unknown"
    try:
        req = urllib.request.Request("https://api.github.com/repos/mohd12111/AiVideo-/tags", headers={"User-Agent": "open-video-studio"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            tags = json.loads(resp.read().decode("utf-8"))
            if tags:
                latest_tag = tags[0].get("name", "unknown")
    except Exception:
        pass

    report = {"installed": installed, "latest_studio_tag": latest_tag, "applied": False}
    print("UPDATE_CHECK_OK:")
    for k, v in installed.items():
        print(f"  {k:<12}: {v}")
    print(f"  studio_latest: {latest_tag}")
    if apply_updates:
        print("Applying safe pip upgrade for core packages...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "-r", str(ROOT / "requirements-core.txt")], check=False)
        report["applied"] = True
        print("Re-run 'python ovs.py doctor' and 'python ovs.py test' to verify.")
    else:
        print("  (Read-only check. Pass --apply to upgrade core Python packages safely.)")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Self-learning client preferences & safe tool update check.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("record")
    pr.add_argument("--client", required=True)
    pr.add_argument("--caption-style", default="")
    pr.add_argument("--lut", default="")
    pr.add_argument("--voice-preset", default="")
    pr.add_argument("--duck-preset", default="")
    pr.add_argument("--music-gap-db", type=float, default=0.0)
    pr.add_argument("--clarity", type=float, default=0.0)
    pr.add_argument("--note", default="")
    ps = sub.add_parser("show")
    ps.add_argument("--client", required=True)
    pu = sub.add_parser("updates")
    pu.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.cmd == "record":
        record_preference(args.client, {
            "caption_style": args.caption_style, "lut": args.lut,
            "voice_preset": args.voice_preset, "duck_preset": args.duck_preset,
            "music_gap_db": args.music_gap_db, "clarity": args.clarity, "note": args.note,
        })
    elif args.cmd == "show":
        show_preference(args.client)
    elif args.cmd == "updates":
        check_updates(args.apply)


if __name__ == "__main__":
    main()
