#!/usr/bin/env python3
"""
Open Video Studio v5.0.0 — Desktop-Grade Local Studio Server.
Serves the unified 9-view SPA + All 51 Modules Hub (`src/studio/ui/index.html`),
SQLite persistent job queue with Cancel & progress (`jobs.py`), safe HTTP 206
byte-range media streaming (`media_stream.py`), streaming 2 GB uploads, and the
8-stage Master Auto-Produce pipeline (`pipeline_runner.py`).

Strictly bound to 127.0.0.1 (never 0.0.0.0). Zero external web frameworks!
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
STUDIO_DIR = Path(__file__).resolve().parent
UI_DIR = STUDIO_DIR / "ui"

sys.path.insert(0, str(SRC / "core"))
sys.path.insert(0, str(STUDIO_DIR))
from paths import CLIENTS_DIR, PRESETS_DIR, list_clients, resolve_project, safe_slug  # noqa: E402
from jobs import JobManager  # noqa: E402
from media_stream import resolve_safe_media, serve_media  # noqa: E402
from pipeline_runner import run_master_pipeline  # noqa: E402

LUTS_DIR = ROOT / "assets" / "luts"
BLUEPRINTS_DIR = PRESETS_DIR / "ad_blueprints"
ARCS_DIR = PRESETS_DIR / "story_arcs"
MAX_UPLOAD_MB = int(os.environ.get("OVS_MAX_UPLOAD_MB", "2048"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
UPLOAD_CHUNK = 1024 * 1024
ALLOWED_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
    ".jpg", ".jpeg", ".png", ".webp",
    ".wav", ".mp3", ".m4a", ".json", ".txt",
}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
ALLOWED_MEDIA_ROOTS = [CLIENTS_DIR, ROOT / "assets"]

JM = JobManager(CLIENTS_DIR / ".ovs_jobs.db")


def safe_filename(name: str) -> str:
    base = Path(name.replace("\\", "/")).name
    base = re.sub(r"[^a-zA-Z0-9._\- ]", "_", base).strip(" .")
    return base or "upload.bin"


def _list_json_dir(d: Path) -> list[dict[str, str]]:
    out = []
    if d.exists():
        for p in sorted(d.glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                out.append({"id": data.get("id", p.stem), "name": data.get("name", p.stem)})
            except Exception:
                continue
    return out


def _probe_deps() -> dict[str, bool]:
    out = {"core": True}
    for mod in ("faster_whisper", "rembg", "librosa"):
        try:
            __import__(mod)
            out[mod] = True
        except Exception:
            out[mod] = False
    return out


def list_meta() -> dict[str, Any]:
    CLIENTS_DIR.mkdir(parents=True, exist_ok=True)
    clients = list_clients() or ["default_client"]
    projects_map: dict[str, list[dict[str, Any]]] = {}
    for c in clients:
        cdir = CLIENTS_DIR / c
        up_root = cdir / "01_raw_uploads"
        projs = []
        if up_root.exists():
            for d in sorted(x for x in up_root.iterdir() if x.is_dir()):
                files = [{"name": f.name, "size": f.stat().st_size, "rel": f.relative_to(ROOT).as_posix()}
                         for f in sorted(d.iterdir()) if f.is_file() and f.suffix.lower() in ALLOWED_EXTS]
                deliv_dir = cdir / "03_final_deliveries" / d.name
                outputs = []
                if deliv_dir.exists():
                    for f in sorted(deliv_dir.rglob("*")):
                        if f.is_file() and f.suffix.lower() in {".mp4", ".png", ".jpg", ".zip", ".md", ".txt"}:
                            outputs.append({"name": f.relative_to(deliv_dir).as_posix(), "size": f.stat().st_size, "rel": f.relative_to(ROOT).as_posix()})
                qa_dir = cdir / "02_auto_workspace" / "analysis_and_scripts" / d.name
                proofs = []
                if qa_dir.exists():
                    for f in sorted(qa_dir.rglob("*.png")):
                        proofs.append({"name": f.name, "rel": f.relative_to(ROOT).as_posix()})
                projs.append({"name": d.name, "files": files, "outputs": outputs, "proofs": proofs})
        projects_map[c] = projs
    luts = sorted(p.name for p in LUTS_DIR.glob("*.cube")) if LUTS_DIR.exists() else []
    music = sorted(f.relative_to(ROOT).as_posix() for f in (ROOT / "assets" / "audio" / "music").glob("*") if f.is_file()) if (ROOT / "assets" / "audio" / "music").exists() else []
    return {
        "version": "5.0.0",
        "clients": clients,
        "client_projects": projects_map,
        "presets": _list_json_dir(PRESETS_DIR),
        "blueprints": _list_json_dir(BLUEPRINTS_DIR),
        "story_arcs": _list_json_dir(ARCS_DIR),
        "motion_styles": _list_json_dir(PRESETS_DIR / "motion_styles"),
        "luts": luts,
        "music": music,
        "deps": _probe_deps(),
        "max_upload_mb": MAX_UPLOAD_MB,
    }


def _static_type(p: Path) -> str:
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
    }.get(p.suffix.lower(), "application/octet-stream")


class StudioHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Any, code: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            f = UI_DIR / "index.html"
            raw = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif path.startswith("/ui/"):
            rel = Path(path[4:]).name
            f = (UI_DIR / rel).resolve()
            if UI_DIR.resolve() not in f.parents or not f.is_file():
                self._send_json({"error": "not found"}, 404)
                return
            raw = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _static_type(f))
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif path == "/api/meta":
            self._send_json(list_meta())
        elif path == "/api/modules":
            sys.path.insert(0, str(ROOT))
            import ovs
            deps = _probe_deps()
            mods = [{"id": k, "script": v.relative_to(ROOT).as_posix()} for k, v in ovs.COMMANDS.items()]
            self._send_json({"count": len(mods), "deps": deps, "modules": mods})
        elif path == "/api/jobs":
            self._send_json({"jobs": JM.list_jobs(25)})
        elif path.startswith("/api/jobs/"):
            jid = path.rsplit("/", 1)[-1]
            job = JM.get_job(jid)
            self._send_json(job if job else {"error": "not found"}, 200 if job else 404)
        elif path == "/api/media":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, ALLOWED_MEDIA_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing media file."}, 403)
                return
            serve_media(self, target)
        else:
            self._send_json({"error": "not found"}, 404)

    def _handle_upload(self, parsed: urllib.parse.ParseResult) -> None:
        qs = urllib.parse.parse_qs(parsed.query)
        client = safe_slug((qs.get("client") or ["default_client"])[0])
        folder = safe_slug((qs.get("folder") or ["project_01"])[0], "project_01")
        fname = safe_filename((qs.get("file") or ["upload.bin"])[0])
        ext = Path(fname).suffix.lower()
        if ext not in ALLOWED_EXTS:
            self._send_json({"error": f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTS))}"}, 415)
            return
        ln_hdr = self.headers.get("Content-Length")
        if ln_hdr is None:
            self._send_json({"error": "Missing Content-Length."}, 411)
            return
        try:
            ln = int(ln_hdr)
        except ValueError:
            self._send_json({"error": "Invalid Content-Length."}, 400)
            return
        if ln < 0 or ln > MAX_UPLOAD_BYTES:
            self._send_json({"error": f"File exceeds {MAX_UPLOAD_MB} MB limit (OVS_MAX_UPLOAD_MB)."}, 413)
            return

        proj = resolve_project(folder, client=client, must_exist=False).ensure()
        dest = (proj.raw_dir / fname).resolve()
        if proj.raw_dir.resolve() not in dest.parents:
            self._send_json({"error": "Invalid path."}, 400)
            return
        part = dest.with_suffix(dest.suffix + ".part")
        written = 0
        try:
            rem = ln
            with part.open("wb") as fh:
                while rem > 0:
                    buf = self.rfile.read(min(UPLOAD_CHUNK, rem))
                    if not buf:
                        break
                    written += len(buf)
                    if written > MAX_UPLOAD_BYTES:
                        raise OverflowError("Upload exceeded limit.")
                    fh.write(buf)
                    rem -= len(buf)
            if written != ln:
                part.unlink(missing_ok=True)
                self._send_json({"error": "Incomplete upload."}, 400)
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
        self._send_json({"ok": True, "client": proj.client, "folder": proj.project, "file": fname, "bytes": written, "rel": dest.relative_to(ROOT).as_posix()})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/upload":
            self._handle_upload(parsed)
            return

        ln = int(self.headers.get("Content-Length", "0"))
        if ln > 2 * 1024 * 1024:
            self._send_json({"error": "JSON too large."}, 413)
            return
        body = self.rfile.read(ln) if ln > 0 else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._send_json({"error": "invalid json"}, 400)
            return

        client = safe_slug(str(data.get("client") or "default_client"))
        folder = safe_slug(str(data.get("folder") or "project_01"), "project_01")
        jkey = f"{client}/{folder}"
        py = sys.executable

        if parsed.path == "/api/jobs/cancel":
            ok = JM.cancel(str(data.get("id") or ""))
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/client/init":
            args = [py, str(SRC / "agency" / "brand_kit.py"), "init", client,
                    "--name", str(data.get("name") or client),
                    "--preset", str(data.get("preset") or "general_clean"),
                    "--accent", str(data.get("accent") or "#d9a441"),
                    "--cta", str(data.get("cta") or "LEARN MORE")]
            p = subprocess.run(args, capture_output=True, text=True)
            self._send_json({"ok": p.returncode == 0, "client": client, "log": (p.stdout + p.stderr).strip()}, 200 if p.returncode == 0 else 500)
            return

        if parsed.path == "/api/open-folder":
            proj = resolve_project(folder, client=client, must_exist=False)
            target = proj.deliveries_dir if data.get("which") == "deliveries" else proj.raw_dir
            target.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
            self._send_json({"ok": True, "path": str(target)})
            return

        if parsed.path == "/api/direct":
            sys.path.insert(0, str(SRC / "core"))
            from director import direct_prompt
            self._send_json({"ok": True, "plan": direct_prompt(str(data.get("prompt") or ""))})
            return

        if parsed.path == "/api/preview-ad-copy":
            sys.path.insert(0, str(SRC / "ads"))
            from ad_builder import validate_and_resolve_copy
            try:
                copy = validate_and_resolve_copy(data, folder, int(data.get("variants", 2)), bool(data.get("allow_placeholders")))
                self._send_json({"ok": True, "copy": copy})
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if parsed.path == "/api/pipeline":
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            jid = JM.enqueue(jkey, f"8-Stage Auto-Produce ({folder})", client, folder,
                             lambda id_: run_master_pipeline(JM, id_, client, folder, data))
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/action":
            action = str(data.get("action") or "")
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            vids = sorted(p for p in proj.raw_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
            src_v = str(vids[0]) if vids else ""
            if action == "thumbnails":
                if not src_v:
                    self._send_json({"error": f"No videos found in {proj.raw_dir}"}, 400)
                    return
                deliv_v = proj.deliveries_dir / f"{proj.project}_MASTER.mp4"
                target_v = str(deliv_v if deliv_v.exists() else src_v)
                title = str(data.get("title") or proj.project.replace("_", " ").upper())
                out_d = proj.deliveries_dir / "thumbnails"
                cmd = [py, str(SRC / "agency" / "thumbnail_maker.py"), "--video", target_v, "--title", title,
                       "--subtitle", str(data.get("subtitle") or ""), "--client", client, "--project", folder,
                       "--out-dir", str(out_d)]
                if data.get("accent"):
                    cmd += ["--accent", str(data["accent"])]
            elif action == "cine-score":
                if not src_v:
                    self._send_json({"error": f"No videos found in {proj.raw_dir}"}, 400)
                    return
                cmd = [py, str(SRC / "core" / "cinematography_qa.py"), "--video", src_v, "--out-dir", str(proj.analysis_dir / "cine_qa")]
            elif action == "understand":
                cmd = [py, str(SRC / "core" / "content_intel.py"), str(proj.raw_dir), "--client", client]
            elif action == "story-edit":
                cmd = [py, str(SRC / "core" / "story_editor.py"), str(proj.raw_dir), "--client", client, "--style", str(data.get("style") or "auto")]
            elif action == "audio-repair":
                if not src_v:
                    self._send_json({"error": f"No videos found in {proj.raw_dir}"}, 400)
                    return
                out_p = proj.previews_dir / f"{proj.project}_audio_clean.mp4"
                cmd = [py, str(SRC / "audio" / "audio_repair.py"), "--input", src_v, "--out", str(out_p), "--repair-preset", str(data.get("preset") or "all_auto")]
            elif action == "style-gallery":
                if not src_v:
                    self._send_json({"error": f"No videos found in {proj.raw_dir}"}, 400)
                    return
                cmd = [py, str(SRC / "graphics" / "style_gallery.py"), "--video", src_v, "--client", client, "--out", str(proj.analysis_dir / "qa" / "STYLE_GALLERY.png")]
            elif action == "audit-source":
                if not src_v:
                    self._send_json({"error": f"No videos found in {proj.raw_dir}"}, 400)
                    return
                cmd = [py, str(SRC / "core" / "source_audit.py"), src_v]
            elif action == "doctor":
                cmd = [py, str(SRC / "core" / "doctor.py"), "--no-write-profile"]
            elif action == "hygiene":
                cmd = [py, str(ROOT / "tests" / "check_repo_hygiene.py")]
            elif action == "updates":
                cmd = [py, str(SRC / "core" / "self_learn.py"), "updates"]
            elif action == "deliver":
                deliv_v = proj.deliveries_dir / f"{proj.project}_MASTER.mp4"
                if not deliv_v.exists() and not src_v:
                    self._send_json({"error": "No video found to package."}, 400)
                    return
                cmd = [py, str(SRC / "agency" / "delivery_pack.py"), "--client", client, "--project", folder,
                       "--video", str(deliv_v if deliv_v.exists() else src_v), "--title", str(data.get("title") or folder.upper())]
            else:
                self._send_json({"error": f"Unknown action '{action}'."}, 400)
                return

            def _run(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, cmd, stage=action)
                JM.update(jid_, status="done" if ok else "error", stage="Complete" if ok else "Failed", progress=100 if ok else 0, result={"tail": tail})

            jid = JM.enqueue(jkey, f"{action} ({folder})", client, folder, _run)
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/run-ad":
            sys.path.insert(0, str(SRC / "ads"))
            from ad_builder import validate_and_resolve_copy
            try:
                validate_and_resolve_copy(data, folder, int(data.get("variants", 2)), bool(data.get("allow_placeholders")))
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
                return
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            (proj.raw_dir / "ad_brief.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
            cmd = [py, str(SRC / "ads" / "ad_builder.py"), folder, "--client", client,
                   "--blueprint", str(data.get("blueprint") or "product_showcase_offer"),
                   "--formats", str(data.get("formats") or "9:16-4k,1:1-4k,16:9-4k"),
                   "--variants", str(int(data.get("variants", 2)))]
            if data.get("allow_placeholders"):
                cmd.append("--allow-placeholders")

            def _run_ad(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, cmd, stage="Generating 4K Ads")
                JM.update(jid_, status="done" if ok else "error", stage="Complete" if ok else "Failed", progress=100 if ok else 0, result={"tail": tail})

            jid = JM.enqueue(jkey, f"4K Ads ({folder})", client, folder, _run_ad)
            self._send_json({"ok": True, "job_id": jid})
            return

        self._send_json({"error": "not found"}, 404)

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Open Video Studio v5.0.0 running at http://127.0.0.1:{port} (max upload: {MAX_UPLOAD_MB} MB)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
