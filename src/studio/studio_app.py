#!/usr/bin/env python3
"""
Open Video Studio v3.3.0 — Local Zero-Token Web UI (Film Mode + Converting Ads Mode).
Pure Python standard library HTTP server — zero web framework dependencies.
Uses canonical clients/<client>/ layout, 4K master defaults, streaming 2 GB uploads
with safe extension allowlisting, active-job locking (HTTP 409), and Ad Copy Preview.
Opens at http://127.0.0.1:8765
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC / "core"))
from paths import CLIENTS_DIR, PRESETS_DIR, list_clients, resolve_project, safe_slug  # noqa: E402

LUTS_DIR = ROOT / "assets" / "luts"
BLUEPRINTS_DIR = PRESETS_DIR / "ad_blueprints"
ARCS_DIR = PRESETS_DIR / "story_arcs"
UI_HTML = Path(__file__).resolve().parent / "studio_ui.html"

MAX_UPLOAD_MB = int(os.environ.get("OVS_MAX_UPLOAD_MB", "2048"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
UPLOAD_CHUNK = 1024 * 1024  # 1 MB streaming chunks
ALLOWED_UPLOAD_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
    ".jpg", ".jpeg", ".png", ".webp",
    ".wav", ".mp3", ".m4a", ".json",
}

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def safe_filename(name: str) -> str:
    # Strip any directory segments and block traversal ("..", absolute paths)
    base = Path(name.replace("\\", "/")).name
    base = re.sub(r"[^a-zA-Z0-9._\- ]", "_", base).strip(" .")
    return base or "upload.bin"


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
    CLIENTS_DIR.mkdir(parents=True, exist_ok=True)
    clients = list_clients()
    client_projects: dict[str, list[dict[str, Any]]] = {}
    for c in clients:
        up_root = CLIENTS_DIR / c / "01_raw_uploads"
        projs = []
        if up_root.exists():
            for d in sorted(x for x in up_root.iterdir() if x.is_dir()):
                files = sorted(f.name for f in d.iterdir() if f.is_file() and f.suffix.lower() in ALLOWED_UPLOAD_EXTS)
                projs.append({"name": d.name, "files": files})
        client_projects[c] = projs
    luts = sorted(p.name for p in LUTS_DIR.glob("*.cube")) if LUTS_DIR.exists() else []
    return {
        "clients": clients or ["default_client"],
        "client_projects": client_projects,
        "presets": _list_json_dir(PRESETS_DIR),
        "blueprints": _list_json_dir(BLUEPRINTS_DIR),
        "story_arcs": _list_json_dir(ARCS_DIR),
        "motion_styles": _list_json_dir(PRESETS_DIR / "motion_styles"),
        "luts": luts,
        "max_upload_mb": MAX_UPLOAD_MB,
    }


def _job_key(client: str, folder: str) -> str:
    return f"{safe_slug(client)}/{safe_slug(folder, 'project_01')}"


def _try_start_job(key: str) -> bool:
    with JOBS_LOCK:
        cur = JOBS.get(key)
        if cur and cur.get("status") == "running":
            return False
        JOBS[key] = {"status": "running", "logs": []}
        return True


def _run_subprocess(job_key: str, cmd: list[str]) -> bool:
    with JOBS_LOCK:
        JOBS[job_key]["logs"].append("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True)
    with JOBS_LOCK:
        if p.stdout.strip():
            JOBS[job_key]["logs"].extend(p.stdout.strip().splitlines()[-14:])
        if p.stderr.strip():
            JOBS[job_key]["logs"].extend(p.stderr.strip().splitlines()[-10:])
    return p.returncode == 0


def run_film_job(client: str, folder: str, opts: dict[str, Any]) -> None:
    jkey = _job_key(client, folder)
    try:
        py = sys.executable
        proj = resolve_project(folder, client=client, must_exist=False).ensure()
        preset = opts.get("preset", "general_clean")
        aspect = opts.get("aspect", "auto")
        clarity = float(opts.get("clarity", 0.14))
        cmd = [
            py, str(SRC / "core" / "auto_edit.py"),
            proj.project, "--client", proj.client,
            "--preset", preset, "--aspect", aspect, "--clarity", f"{clarity:.2f}",
            "--caption-style", str(opts.get("caption_style", "auto")),
            "--voice-preset", str(opts.get("voice_preset", "auto")),
            "--duck-preset", str(opts.get("duck_preset", "auto")),
            "--music-gap-db", str(float(opts.get("music_gap_db", 18.0))),
            "--voice-gain-db", str(float(opts.get("voice_gain_db", 0.0))),
        ]
        if opts.get("auto_plan"):
            cmd.append("--auto-plan")
        ok = _run_subprocess(jkey, cmd)
        polished = proj.polished_video
        if ok and polished.exists():
            stage_video = polished
            target_res = opts.get("resolution", "4k")
            target_fps = str(int(opts.get("fps", 30)))
            target_prof = opts.get("quality_profile", "auto")
            if opts.get("actor_restore"):
                restored_out = proj.previews_dir / f"{proj.project}_actor_restored.mp4"
                ok_restore = _run_subprocess(jkey, [
                    py, str(SRC / "media" / "actor_restore.py"),
                    "--input", str(stage_video), "--out", str(restored_out),
                    "--target-res", target_res, "--mode", "natural_cpu",
                    "--compare", str(proj.analysis_dir / "qa" / "actor_before_after.png"),
                ])
                if ok_restore and restored_out.exists():
                    stage_video = restored_out
            if opts.get("auto_repair_audio"):
                repaired_out = proj.previews_dir / f"{proj.project}_audio_repaired.mp4"
                ok_rep = _run_subprocess(jkey, [
                    py, str(SRC / "audio" / "audio_repair.py"),
                    "--input", str(stage_video), "--out", str(repaired_out),
                    "--repair-preset", "all_auto",
                ])
                if ok_rep and repaired_out.exists():
                    stage_video = repaired_out
            if opts.get("fix_exposure"):
                exp_out = proj.previews_dir / f"{proj.project}_exposed.mp4"
                ok_exp = _run_subprocess(jkey, [
                    py, str(SRC / "media" / "local_polish.py"),
                    str(stage_video), str(exp_out), "--fix-exposure", "--clarity", "0.0",
                ])
                if ok_exp and exp_out.exists():
                    stage_video = exp_out
            if opts.get("film_look"):
                cinema_out = proj.previews_dir / f"{proj.project}_cinema_master.mp4"
                lut = ROOT / "assets" / "luts" / opts.get("lut", "neutral_film_balance.cube")
                _run_subprocess(jkey, [
                    py, str(SRC / "media" / "film_emulation.py"),
                    "--input", str(stage_video), "--out", str(cinema_out),
                    "--lut", str(lut), "--halation", str(opts.get("halation", 0.0)),
                ])
                if cinema_out.exists():
                    stage_video = cinema_out
            master_out = proj.previews_dir / f"{proj.project}_{target_res}_{target_fps}p_{target_prof}.mp4"
            _run_subprocess(jkey, [
                py, str(SRC / "media" / "master_export.py"),
                "--input", str(stage_video), "--out", str(master_out),
                "--res", target_res, "--fps", target_fps, "--profile", target_prof,
            ])
            final_vid = master_out if master_out.exists() else stage_video
            _run_subprocess(jkey, [
                py, str(SRC / "core" / "qa_report.py"),
                "--video", str(final_vid),
                "--ref", str(proj.merged_video) if proj.merged_video.exists() else "",
                "--out-dir", str(proj.analysis_dir / "qa"),
            ])
        with JOBS_LOCK:
            JOBS[jkey]["status"] = "done" if ok else "error"
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[jkey]["logs"].append(f"ERROR: {exc}")
            JOBS[jkey]["status"] = "error"


def run_ad_job(client: str, folder: str, opts: dict[str, Any]) -> None:
    jkey = _job_key(client, folder)
    try:
        proj = resolve_project(folder, client=client, must_exist=False).ensure()
        brief = {
            "business_name": str(opts.get("business_name", "")).strip(),
            "business_type": str(opts.get("business_type", "ecommerce_product")).strip(),
            "hook_a": str(opts.get("hook_a", "")).strip(),
            "hook_b": str(opts.get("hook_b", "")).strip(),
            "key_benefit": str(opts.get("key_benefit", "")).strip(),
            "offer": str(opts.get("offer", "")).strip(),
            "trust_fact": str(opts.get("trust_fact", "")).strip(),
            "cta": str(opts.get("cta", "")).strip(),
            "brand_color": str(opts.get("brand_color", "")).strip(),
        }
        (proj.raw_dir / "ad_brief.json").write_text(json.dumps(brief, indent=2), encoding="utf-8")
        cmd = [
            sys.executable, str(SRC / "ads" / "ad_builder.py"),
            proj.project, "--client", proj.client,
            "--blueprint", opts.get("blueprint", "product_showcase_offer"),
            "--formats", opts.get("formats", "9:16-4k,1:1-4k"),
            "--variants", str(int(opts.get("variants", 2))),
        ]
        if opts.get("allow_placeholders"):
            cmd.append("--allow-placeholders")
        ok = _run_subprocess(jkey, cmd)
        with JOBS_LOCK:
            JOBS[jkey]["status"] = "done" if ok else "error"
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[jkey]["logs"].append(f"ERROR: {exc}")
            JOBS[jkey]["status"] = "error"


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
        elif parsed.path.startswith("/api/status"):
            qs = urllib.parse.parse_qs(parsed.query)
            client = safe_slug((qs.get("client") or ["default_client"])[0])
            folder = safe_slug((qs.get("folder") or [parsed.path.rsplit("/", 1)[-1]])[0], "project_01")
            jkey = _job_key(client, folder)
            with JOBS_LOCK:
                self._send_json(JOBS.get(jkey, {"status": "idle", "logs": []}))
        else:
            self._send_json({"error": "not found"}, 404)

    def _handle_upload(self, parsed: urllib.parse.ParseResult) -> None:
        qs = urllib.parse.parse_qs(parsed.query)
        client = safe_slug((qs.get("client") or ["default_client"])[0])
        folder = safe_slug((qs.get("folder") or ["project_01"])[0], "project_01")
        raw_name = (qs.get("file") or ["upload.bin"])[0]
        fname = safe_filename(raw_name)
        ext = Path(fname).suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXTS:
            self._send_json({
                "error": f"Unsupported file type '{ext or '(none)'}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTS))}"
            }, 415)
            return

        ln_header = self.headers.get("Content-Length")
        if ln_header is None:
            self._send_json({"error": "Missing Content-Length header."}, 411)
            return
        try:
            ln = int(ln_header)
        except ValueError:
            self._send_json({"error": "Invalid Content-Length header."}, 400)
            return
        if ln < 0 or ln > MAX_UPLOAD_BYTES:
            self._send_json({
                "error": f"File too large ({round(ln / (1024*1024), 1)} MB). Max allowed is {MAX_UPLOAD_MB} MB (set OVS_MAX_UPLOAD_MB to adjust)."
            }, 413)
            return

        proj = resolve_project(folder, client=client, must_exist=False).ensure()
        dest = (proj.raw_dir / fname).resolve()
        # Final path-traversal assertion
        if proj.raw_dir.resolve() not in dest.parents:
            self._send_json({"error": "Invalid destination path."}, 400)
            return

        part = dest.with_suffix(dest.suffix + ".part")
        written = 0
        try:
            remaining = ln
            with part.open("wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(UPLOAD_CHUNK, remaining))
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise OverflowError("Upload exceeded maximum allowed size.")
                    fh.write(chunk)
                    remaining -= len(chunk)
            if written != ln:
                part.unlink(missing_ok=True)
                self._send_json({"error": "Incomplete upload received."}, 400)
                return
            part.replace(dest)
        except OverflowError as exc:
            part.unlink(missing_ok=True)
            self._send_json({"error": str(exc)}, 413)
            return
        except Exception as exc:
            part.unlink(missing_ok=True)
            self._send_json({"error": f"Upload failed: {exc}"}, 500)
            return

        self._send_json({"ok": True, "client": proj.client, "folder": proj.project, "path": str(dest), "bytes": written})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/upload":
            self._handle_upload(parsed)
            return

        ln = int(self.headers.get("Content-Length", "0"))
        if ln > 2 * 1024 * 1024:
            self._send_json({"error": "JSON payload too large."}, 413)
            return
        body = self.rfile.read(ln) if ln > 0 else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._send_json({"error": "invalid json"}, 400)
            return

        client = safe_slug(data.get("client", "default_client"))
        folder = safe_slug(data.get("folder", "project_01"), "project_01")

        if parsed.path == "/api/direct":
            sys.path.insert(0, str(SRC / "core"))
            from director import direct_prompt
            plan = direct_prompt(str(data.get("prompt", "")))
            self._send_json({"ok": True, "plan": plan})
            return

        if parsed.path == "/api/cine-score":
            proj = resolve_project(folder, client=client, must_exist=False)
            vids = sorted(p for p in proj.raw_dir.iterdir() if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}) if proj.raw_dir.exists() else []
            if not vids:
                self._send_json({"ok": False, "error": f"No video clips found in {proj.raw_dir}"}, 404)
                return
            sys.path.insert(0, str(SRC / "core"))
            from cinematography_qa import analyze_cinematography
            res = analyze_cinematography(vids[0], proj.analysis_dir / "cine_qa")
            self._send_json({"ok": True, "cine": res})
            return

        if parsed.path == "/api/understand":
            proj = resolve_project(folder, client=client, must_exist=False)
            if not proj.raw_dir.exists():
                self._send_json({"ok": False, "error": f"Project folder not found: {proj.raw_dir}"}, 404)
                return
            sys.path.insert(0, str(SRC / "core"))
            from content_intel import understand_project
            try:
                res = understand_project(str(proj.raw_dir), client=proj.client)
                self._send_json({"ok": True, "intel": res})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)
            return

        if parsed.path == "/api/preview-ad-copy":
            sys.path.insert(0, str(SRC / "ads"))
            from ad_builder import validate_and_resolve_copy
            try:
                copy = validate_and_resolve_copy(
                    data, folder, int(data.get("variants", 2)),
                    allow_placeholders=bool(data.get("allow_placeholders", False)),
                )
                self._send_json({"ok": True, "copy": copy})
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        jkey = _job_key(client, folder)
        if parsed.path == "/api/run-film":
            if not _try_start_job(jkey):
                self._send_json({"error": f"Job already running for '{jkey}'. Wait for it to finish."}, 409)
                return
            threading.Thread(target=run_film_job, args=(client, folder, data), daemon=True).start()
            self._send_json({"ok": True, "client": client, "folder": folder, "job_key": jkey})
        elif parsed.path == "/api/run-ad":
            sys.path.insert(0, str(SRC / "ads"))
            from ad_builder import validate_and_resolve_copy
            try:
                validate_and_resolve_copy(
                    data, folder, int(data.get("variants", 2)),
                    allow_placeholders=bool(data.get("allow_placeholders", False)),
                )
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
                return
            if not _try_start_job(jkey):
                self._send_json({"error": f"Job already running for '{jkey}'. Wait for it to finish."}, 409)
                return
            threading.Thread(target=run_ad_job, args=(client, folder, data), daemon=True).start()
            self._send_json({"ok": True, "client": client, "folder": folder, "job_key": jkey})
        else:
            self._send_json({"error": "not found"}, 404)

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Open Video Studio v3.3.0 running at http://127.0.0.1:{port} (max upload: {MAX_UPLOAD_MB} MB)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
