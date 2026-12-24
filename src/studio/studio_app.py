#!/usr/bin/env python3
"""
Open Video Studio v2.0 — Local Zero-Token Web UI (Film Mode + Converting Ads Mode).
Pure Python standard library HTTP server — zero web framework dependencies.
Opens at http://127.0.0.1:8765
"""
from __future__ import annotations

import json
import mimetypes
import re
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
PRESETS_DIR = ROOT / "presets"
LUTS_DIR = ROOT / "assets" / "luts"
BLUEPRINTS_DIR = PRESETS_DIR / "ad_blueprints"
ARCS_DIR = PRESETS_DIR / "story_arcs"
SRC = ROOT / "src"
UI_HTML = Path(__file__).resolve().parent / "studio_ui.html"

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", name.strip()) or "project_01"


def _list_json_dir(directory: Path) -> list[dict[str, str]]:
    out = []
    if directory.exists():
        for p in sorted(directory.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append({"id": d.get("id", p.stem), "name": d.get("name", p.stem)})
            except Exception:
                continue
    return out


def list_meta() -> dict[str, Any]:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    folders = []
    for d in sorted(x for x in UPLOADS.iterdir() if x.is_dir()):
        files = sorted(f.name for f in d.iterdir() if f.is_file() and f.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".jpg", ".jpeg", ".png", ".webp"})
        folders.append({"name": d.name, "files": files})
    luts = sorted(p.name for p in LUTS_DIR.glob("*.cube")) if LUTS_DIR.exists() else []
    return {
        "presets": _list_json_dir(PRESETS_DIR),
        "blueprints": _list_json_dir(BLUEPRINTS_DIR),
        "story_arcs": _list_json_dir(ARCS_DIR),
        "luts": luts,
        "folders": folders,
    }


def list_presets() -> list[dict[str, str]]:
    return _list_json_dir(PRESETS_DIR)


def _run_subprocess(job_key: str, cmd: list[str]) -> bool:
    with JOBS_LOCK:
        JOBS[job_key]["logs"].append("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True)
    with JOBS_LOCK:
        if p.stdout.strip():
            JOBS[job_key]["logs"].extend(p.stdout.strip().splitlines()[-12:])
        if p.stderr.strip():
            JOBS[job_key]["logs"].extend(p.stderr.strip().splitlines()[-8:])
    return p.returncode == 0


def run_film_job(folder: str, opts: dict[str, Any]) -> None:
    try:
        py = sys.executable
        preset = opts.get("preset", "general_clean")
        aspect = opts.get("aspect", "9:16")
        ok = _run_subprocess(folder, [py, str(SRC / "core" / "auto_edit.py"), folder, "--preset", preset, "--aspect", aspect])
        polished = PREVIEWS / f"{folder}_polished_preview.mp4"
        if ok and polished.exists():
            stage_video = polished
            if opts.get("actor_restore"):
                target_res = opts.get("resolution", "1080p")
                restored_out = PREVIEWS / f"{folder}_actor_restored.mp4"
                ok_restore = _run_subprocess(folder, [
                    py, str(SRC / "media" / "actor_restore.py"),
                    "--input", str(stage_video), "--out", str(restored_out),
                    "--target-res", target_res, "--mode", "natural_cpu",
                    "--compare", str(ANALYSIS / folder / "qa" / "actor_before_after.png"),
                ])
                if ok_restore and restored_out.exists():
                    stage_video = restored_out
            if opts.get("film_look"):
                cinema_out = PREVIEWS / f"{folder}_cinema_master.mp4"
                lut = ROOT / "assets" / "luts" / opts.get("lut", "neutral_film_balance.cube")
                _run_subprocess(folder, [
                    py, str(SRC / "media" / "film_emulation.py"),
                    "--input", str(stage_video), "--out", str(cinema_out),
                    "--lut", str(lut), "--halation", str(opts.get("halation", 0.0)),
                ])
                if cinema_out.exists():
                    stage_video = cinema_out
            if opts.get("film_look") or opts.get("actor_restore"):
                target_res = opts.get("resolution", "1080p")
                target_fps = str(int(opts.get("fps", 30)))
                target_prof = opts.get("quality_profile", "auto")
                master_out = PREVIEWS / f"{folder}_{target_res}_{target_fps}p_{target_prof}.mp4"
                _run_subprocess(folder, [
                    py, str(SRC / "media" / "master_export.py"),
                    "--input", str(stage_video), "--out", str(master_out),
                    "--res", target_res, "--fps", target_fps, "--profile", target_prof,
                ])
                _run_subprocess(folder, [
                    py, str(SRC / "core" / "qa_report.py"),
                    "--video", str(master_out if master_out.exists() else stage_video),
                    "--out-dir", str(ANALYSIS / folder / "qa"),
                ])
        with JOBS_LOCK:
            JOBS[folder]["status"] = "done" if ok else "error"
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[folder]["logs"].append(f"ERROR: {exc}")
            JOBS[folder]["status"] = "error"


def run_ad_job(folder: str, opts: dict[str, Any]) -> None:
    try:
        cdir = UPLOADS / folder
        cdir.mkdir(parents=True, exist_ok=True)
        brief = {
            "business_name": opts.get("business_name", folder),
            "business_type": opts.get("business_type", "ecommerce_product"),
            "hook_a": opts.get("hook_a", ""),
            "hook_b": opts.get("hook_b", ""),
            "key_benefit": opts.get("key_benefit", ""),
            "offer": opts.get("offer", ""),
            "trust_fact": opts.get("trust_fact", ""),
            "cta": opts.get("cta", "SHOP NOW"),
            "brand_color": opts.get("brand_color", ""),
        }
        (cdir / "ad_brief.json").write_text(json.dumps(brief, indent=2), encoding="utf-8")
        ok = _run_subprocess(folder, [
            sys.executable, str(SRC / "ads" / "ad_builder.py"), folder,
            "--blueprint", opts.get("blueprint", "product_showcase_offer"),
            "--formats", opts.get("formats", "9:16,1:1"),
            "--variants", str(int(opts.get("variants", 2))),
        ])
        with JOBS_LOCK:
            JOBS[folder]["status"] = "done" if ok else "error"
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[folder]["logs"].append(f"ERROR: {exc}")
            JOBS[folder]["status"] = "error"


class StudioHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Any, code: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            raw = UI_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif parsed.path == "/api/meta":
            self._send_json(list_meta())
        elif parsed.path.startswith("/api/status/"):
            key = safe_name(parsed.path.rsplit("/", 1)[-1])
            with JOBS_LOCK:
                self._send_json(JOBS.get(key, {"status": "idle", "logs": []}))
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        ln = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(ln) if ln > 0 else b"{}"
        if parsed.path == "/api/upload":
            qs = urllib.parse.parse_qs(parsed.query)
            folder = safe_name((qs.get("folder") or ["video_01"])[0])
            fname = Path((qs.get("file") or ["upload.bin"])[0]).name
            dest = UPLOADS / folder / fname
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            self._send_json({"ok": True, "path": str(dest), "bytes": len(body)})
            return
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._send_json({"error": "invalid json"}, 400)
            return
        folder = safe_name(data.get("folder", "video_01"))
        with JOBS_LOCK:
            JOBS[folder] = {"status": "running", "logs": []}
        if parsed.path == "/api/run-film":
            threading.Thread(target=run_film_job, args=(folder, data), daemon=True).start()
            self._send_json({"ok": True, "folder": folder})
        elif parsed.path == "/api/run-ad":
            threading.Thread(target=run_ad_job, args=(folder, data), daemon=True).start()
            self._send_json({"ok": True, "folder": folder})
        else:
            self._send_json({"error": "not found"}, 404)

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Open Video Studio v2.0 running at http://127.0.0.1:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
