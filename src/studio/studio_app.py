#!/usr/bin/env python3
"""
Local Zero-Token Video Studio Web App (Universal — Works for ANY Product or Business)
Pure Python standard library HTTP server — ZERO external web dependencies, ZERO AI tokens!

Lets anyone:
  - Create/select a project folder inside 01_raw_uploads/
  - Upload raw clips (1.mp4, 2.mp4, 3.mp4...) straight from the browser
  - Choose ANY industry preset (general_clean, industrial_mechanical, ecommerce_product,
    food_beverage, real_estate_local, software_saas)
  - Choose aspect ratio, transition, stabilization, RNNoise+LUT polish, offline Whisper captions
  - Click "Process Video" -> Analyze -> Merge (1 -> 2 -> 3) -> Polish -> Captions -> EDL + Preview!
  - Watch the preview directly inside the browser!

Usage:
  python scripts/studio_app.py
  (Opens http://127.0.0.1:8765)
"""

from __future__ import annotations

import json
import mimetypes
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
UPLOADS = ROOT / "01_raw_uploads"
PREVIEWS = ROOT / "06_previews"
ANALYSIS = ROOT / "03_analysis_and_scripts"
PRESETS_DIR = ROOT / "presets" if (ROOT / "presets").exists() else (ROOT / "04_assets_and_elements" / "presets")
SRC = ROOT / "src"
UI_HTML = Path(__file__).resolve().parent / "studio_ui.html"

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def safe_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", name.strip())
    return cleaned or "video_01"


def list_presets() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if PRESETS_DIR.exists():
        for p in sorted(PRESETS_DIR.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append({"id": d.get("id", p.stem), "name": d.get("name", p.stem), "description": d.get("description", "")})
            except Exception:
                continue
    return out


def list_folders() -> list[dict[str, Any]]:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    folders: list[dict[str, Any]] = []
    for d in sorted([x for x in UPLOADS.iterdir() if x.is_dir()]):
        clips = sorted([f.name for f in d.iterdir() if f.is_file() and f.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}])
        prev_polished = PREVIEWS / f"{d.name}_polished_preview.mp4"
        prev_raw = PREVIEWS / f"{d.name}_preview.mp4"
        preview = prev_polished.name if prev_polished.exists() else (prev_raw.name if prev_raw.exists() else None)
        edl = (ANALYSIS / d.name / f"{d.name}.edl").exists()
        folders.append({"name": d.name, "clips": clips, "preview": preview, "has_edl": edl})
    return folders


def run_job(folder: str, opts: dict[str, Any]) -> None:
    def log(msg: str) -> None:
        with JOBS_LOCK:
            JOBS[folder]["logs"].append(msg)

    try:
        with JOBS_LOCK:
            JOBS[folder] = {"status": "running", "logs": [f"Starting zero-token pipeline for '{folder}'..."], "preview": None, "edl": None}

        # 1. Analyze + Merge (1 -> 2 -> 3) + Preview
        cmd1 = [
            sys.executable, str(SRC / "media" / "video_pipeline.py"), folder,
            "--preset", opts.get("preset", "general_clean"),
            "--aspect", opts.get("aspect", "auto"),
            "--transition", opts.get("transition", "cut"),
        ]
        if opts.get("stabilize"):
            cmd1.append("--stabilize")
        log("Step 1/4: Analyzing clips & merging in order (1 -> 2 -> 3)...")
        p1 = subprocess.run(cmd1, capture_output=True, text=True)
        if p1.returncode != 0:
            raise RuntimeError(p1.stderr.strip() or p1.stdout.strip() or "video_pipeline.py failed")
        log("Merge complete.")

        merged_path = ROOT / "02_merged_rough_cuts" / f"{folder}_merged.mp4"
        ass_path = None

        # 2. Optional Offline Transcription (faster-whisper, 0 AI tokens)
        if opts.get("transcribe"):
            log("Step 2/4: Running offline faster-whisper transcription...")
            cmd2 = [
                sys.executable, str(SRC / "audio" / "local_transcribe.py"), str(merged_path),
                "--out-dir", str(ANALYSIS / folder),
                "--model", opts.get("whisper_model", "base"),
            ]
            if opts.get("aspect") == "9:16":
                cmd2.append("--vertical")
            p2 = subprocess.run(cmd2, capture_output=True, text=True)
            if p2.returncode == 0:
                candidate = ANALYSIS / folder / "captions.ass"
                if candidate.exists():
                    ass_path = candidate
                log("Offline captions generated (SRT + frameless ASS).")
            else:
                log(f"Transcription warning: {p2.stderr.strip()[:200]}")

        # 3. Optional Human-Grade Finishing Pass (RNNoise + shared 3D LUT + grain + -14 LUFS)
        final_preview = PREVIEWS / f"{folder}_preview.mp4"
        if opts.get("polish", True):
            log("Step 3/4: Applying RNNoise + Neutral Film LUT + grain + -14 LUFS...")
            polished_out = PREVIEWS / f"{folder}_polished_preview.mp4"
            cmd3 = [sys.executable, str(SRC / "media" / "local_polish.py"), str(merged_path), str(polished_out)]
            if ass_path:
                cmd3 += ["--ass", str(ass_path)]
            p3 = subprocess.run(cmd3, capture_output=True, text=True)
            if p3.returncode == 0:
                final_preview = polished_out
                log("Human-grade polish complete.")
            else:
                log(f"Polish warning (falling back to rough preview): {p3.stderr.strip()[:200]}")

        # 4. Export universal editable EDL timeline (opens in DaVinci Resolve / Kdenlive / Premiere)
        log("Step 4/4: Exporting editable .edl timeline...")
        p4 = subprocess.run([sys.executable, str(SRC / "media" / "export_otio.py"), folder], capture_output=True, text=True)
        edl_out = ANALYSIS / folder / f"{folder}.edl"
        edl_name = edl_out.name if (p4.returncode == 0 and edl_out.exists()) else None
        if edl_name:
            log(f"Editable timeline saved: {edl_name}")

        with JOBS_LOCK:
            JOBS[folder]["status"] = "done"
            JOBS[folder]["preview"] = final_preview.name if final_preview.exists() else None
            JOBS[folder]["edl"] = edl_name
            JOBS[folder]["logs"].append("All done! Preview is ready below.")
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[folder]["status"] = "error"
            JOBS[folder]["logs"].append(f"ERROR: {exc}")


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # quiet console
        return

    def send_json(self, payload: Any, code: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            raw = UI_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/state":
            with JOBS_LOCK:
                jobs_copy = json.loads(json.dumps(JOBS))
            self.send_json({"presets": list_presets(), "folders": list_folders(), "jobs": jobs_copy})
            return

        if path.startswith("/media/preview/"):
            fname = Path(urllib.parse.unquote(path.removeprefix("/media/preview/"))).name
            fpath = PREVIEWS / fname
            if not fpath.exists():
                self.send_error(404)
                return
            data = fpath.read_bytes()
            ctype = mimetypes.guess_type(fpath.name)[0] or "video/mp4"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path.startswith("/media/edl/"):
            parts = urllib.parse.unquote(path.removeprefix("/media/edl/")).split("/")
            if len(parts) == 2:
                folder = safe_name(parts[0])
                fname = Path(parts[1]).name
                fpath = ANALYSIS / folder / fname
                if fpath.exists():
                    data = fpath.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
            self.send_error(404)
            return

        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/folder":
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            name = safe_name(body.get("name", "video_new"))
            (UPLOADS / name).mkdir(parents=True, exist_ok=True)
            self.send_json({"ok": True, "name": name})
            return

        if path == "/api/upload":
            qs = urllib.parse.parse_qs(parsed.query)
            folder = safe_name(qs.get("folder", ["video_01"])[0])
            filename = Path(urllib.parse.unquote(qs.get("filename", ["clip.mp4"])[0])).name
            target_dir = UPLOADS / folder
            target_dir.mkdir(parents=True, exist_ok=True)
            length = int(self.headers.get("Content-Length", "0"))
            data = self.rfile.read(length)
            (target_dir / filename).write_bytes(data)
            self.send_json({"ok": True, "folder": folder, "filename": filename, "bytes": len(data)})
            return

        if path == "/api/process":
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            folder = safe_name(body.get("folder", "video_01"))
            with JOBS_LOCK:
                if JOBS.get(folder, {}).get("status") == "running":
                    self.send_json({"ok": False, "error": "Job already running for this folder"}, 409)
                    return
            t = threading.Thread(target=run_job, args=(folder, body), daemon=True)
            t.start()
            self.send_json({"ok": True, "folder": folder})
            return

        self.send_error(404)


def main() -> None:
    port = 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Zero-Token Local Video Studio running at http://127.0.0.1:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
