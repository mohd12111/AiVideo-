#!/usr/bin/env python3
"""
Open Video Studio v5.1.0 — Desktop-Grade Local Studio Server (Light Mode Pro UI).
Adds cached real video thumbnail generation (/api/thumb), rich all-clients & all-episodes
RAW vs. EDITED metadata, new episode creation (/api/project/init), and safe media deletion.
Strictly bound to 127.0.0.1. Zero external web frameworks!
"""
from __future__ import annotations

import hashlib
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
THUMB_CACHE = CLIENTS_DIR / ".ovs_thumbs"
MAX_UPLOAD_MB = int(os.environ.get("OVS_MAX_UPLOAD_MB", "2048"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
UPLOAD_CHUNK = 1024 * 1024
ALLOWED_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
    ".jpg", ".jpeg", ".png", ".webp",
    ".wav", ".mp3", ".m4a", ".json", ".txt",
}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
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


def _make_cached_thumb(target: Path) -> Path | None:
    """Extract & cache a crisp 480px JPEG poster frame for any client video/image (fast, local)."""
    ext = target.suffix.lower()
    if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
        return None
    THUMB_CACHE.mkdir(parents=True, exist_ok=True)
    sig = f"{target.resolve()}|{target.stat().st_mtime_ns}|{target.stat().st_size}"
    digest = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:16]
    cache_jpg = THUMB_CACHE / f"{digest}.jpg"
    if cache_jpg.exists() and cache_jpg.stat().st_size > 200:
        return cache_jpg
    try:
        if ext in IMAGE_EXTS:
            from PIL import Image, ImageOps
            img = Image.open(target).convert("RGB")
            img = ImageOps.fit(img, (480, 270), method=Image.Resampling.LANCZOS, centering=(0.5, 0.35))
            img.save(cache_jpg, "JPEG", quality=82)
            return cache_jpg
        # Fast FFmpeg seek to 1.0s (fallback to 0.0s for very short clips)
        for ss in ("1.0", "0.2", "0.0"):
            r = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", ss, "-i", str(target), "-frames:v", "1",
                "-vf", "scale=480:-2:flags=lanczos", "-q:v", "4", str(cache_jpg),
            ], capture_output=True, timeout=10)
            if r.returncode == 0 and cache_jpg.exists() and cache_jpg.stat().st_size > 200:
                return cache_jpg
    except Exception:
        return None
    return None


def _file_entry(f: Path, bucket: str) -> dict[str, Any]:
    ext = f.suffix.lower()
    kind = "video" if ext in VIDEO_EXTS else ("image" if ext in IMAGE_EXTS else "other")
    return {
        "name": f.name,
        "size": f.stat().st_size,
        "mtime": int(f.stat().st_mtime),
        "rel": f.relative_to(ROOT).as_posix(),
        "kind": kind,
        "bucket": bucket,
    }


def list_meta() -> dict[str, Any]:
    CLIENTS_DIR.mkdir(parents=True, exist_ok=True)
    clients = list_clients()
    client_cards: list[dict[str, Any]] = []
    projects_map: dict[str, list[dict[str, Any]]] = {}

    for c in clients:
        cdir = CLIENTS_DIR / c
        # Load brand.json if available
        brand = {"name": c.replace("_", " ").title(), "accent": "#2563eb", "preset": "general_clean", "logo_rel": ""}
        bj = cdir / "brand.json"
        if bj.exists():
            try:
                bd = json.loads(bj.read_text(encoding="utf-8"))
                brand["name"] = bd.get("name") or brand["name"]
                brand["accent"] = bd.get("accent_color") or bd.get("accent") or brand["accent"]
                brand["preset"] = bd.get("preset") or brand["preset"]
            except Exception:
                pass
        lg_dir = cdir / "assets" / "logos"
        if lg_dir.exists():
            logos = sorted(p for p in lg_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
            if logos:
                brand["logo_rel"] = logos[0].relative_to(ROOT).as_posix()

        # Union episode names from BOTH 01_raw_uploads/ and 03_final_deliveries/
        up_root = cdir / "01_raw_uploads"
        deliv_root = cdir / "03_final_deliveries"
        ep_names: set[str] = set()
        if up_root.exists():
            ep_names |= {d.name for d in up_root.iterdir() if d.is_dir()}
        if deliv_root.exists():
            ep_names |= {d.name for d in deliv_root.iterdir() if d.is_dir()}

        projs: list[dict[str, Any]] = []
        raw_total = edited_total = 0
        cover_rel = ""

        for ep in sorted(ep_names):
            raw_dir = up_root / ep
            deliv_dir = deliv_root / ep
            qa_dir = cdir / "02_auto_workspace" / "analysis_and_scripts" / ep

            raw_files = [_file_entry(f, "raw") for f in sorted(raw_dir.iterdir()) if f.is_file() and f.suffix.lower() in ALLOWED_EXTS] if raw_dir.exists() else []
            edited_files: list[dict[str, Any]] = []
            thumbs: list[dict[str, Any]] = []
            if deliv_dir.exists():
                for f in sorted(deliv_dir.rglob("*")):
                    if not f.is_file():
                        continue
                    ext = f.suffix.lower()
                    entry = _file_entry(f, "edited")
                    entry["name"] = f.relative_to(deliv_dir).as_posix()
                    if ext in VIDEO_EXTS or ext in {".zip", ".md", ".txt"}:
                        edited_files.append(entry)
                    elif ext in IMAGE_EXTS:
                        thumbs.append(entry)

            proofs = []
            if qa_dir.exists():
                for f in sorted(qa_dir.rglob("*.png")):
                    proofs.append({"name": f.name, "rel": f.relative_to(ROOT).as_posix()})

            # Pick best episode poster (edited thumbnail -> edited video -> raw video -> raw image)
            ep_poster = ""
            for cand_list, filt in (
                (thumbs, lambda x: "THUMBNAIL_16x9" in x["name"] or "THUMB_01" in x["name"]),
                (thumbs, lambda x: "THUMB" in x["name"].upper()),
                (edited_files, lambda x: x["kind"] == "video"),
                (raw_files, lambda x: x["kind"] == "video"),
                (raw_files, lambda x: x["kind"] == "image"),
            ):
                hit = next((x for x in cand_list if filt(x)), None)
                if hit:
                    ep_poster = hit["rel"]
                    break
            if not cover_rel and ep_poster:
                cover_rel = ep_poster

            raw_v_cnt = sum(1 for x in raw_files if x["kind"] == "video")
            ad_v_cnt = sum(1 for x in edited_files if x["kind"] == "video" and "/ads/" in x["rel"].lower())
            ed_v_cnt = sum(1 for x in edited_files if x["kind"] == "video" and "/ads/" not in x["rel"].lower())
            raw_total += raw_v_cnt
            edited_total += ed_v_cnt + ad_v_cnt

            projs.append({
                "name": ep,
                "client": c,
                "poster_rel": ep_poster,
                "raw_videos": raw_v_cnt,
                "edited_videos": ed_v_cnt,
                "ad_videos": ad_v_cnt,
                "thumb_count": len(thumbs),
                "files": raw_files,
                "outputs": edited_files,
                "thumbs": thumbs,
                "proofs": proofs,
            })

        projects_map[c] = projs
        client_cards.append({
            "slug": c,
            "name": brand["name"],
            "accent": brand["accent"],
            "preset": brand["preset"],
            "logo_rel": brand["logo_rel"],
            "cover_rel": cover_rel,
            "episode_count": len(projs),
            "raw_video_count": raw_total,
            "edited_video_count": edited_total,
        })

    luts = sorted(p.name for p in LUTS_DIR.glob("*.cube")) if LUTS_DIR.exists() else []
    music = sorted(f.relative_to(ROOT).as_posix() for f in (ROOT / "assets" / "audio" / "music").glob("*") if f.is_file()) if (ROOT / "assets" / "audio" / "music").exists() else []
    return {
        "version": "5.5.0",
        "clients": clients or ["default_client"],
        "client_cards": client_cards,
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
            raw = (UI_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif path.startswith("/ui/") or path in ("/styles.css", "/app.js", "/modules_data.js"):
            rel = Path(path[4:] if path.startswith("/ui/") else path[1:]).name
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
            mods = [{"id": k, "script": v.relative_to(ROOT).as_posix()} for k, v in ovs.COMMANDS.items()]
            self._send_json({"count": len(mods), "deps": _probe_deps(), "modules": mods})
        elif path == "/api/jobs":
            self._send_json({"jobs": JM.list_jobs(25)})
        elif path.startswith("/api/jobs/"):
            job = JM.get_job(path.rsplit("/", 1)[-1])
            self._send_json(job if job else {"error": "not found"}, 200 if job else 404)
        elif path == "/api/thumb":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, ALLOWED_MEDIA_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing"}, 403)
                return
            jpg = _make_cached_thumb(target)
            if jpg is None:
                self._send_json({"error": "Cannot generate thumbnail"}, 404)
                return
            raw = jpg.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "max-age=3600")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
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
        folder = safe_slug((qs.get("folder") or ["episode_01"])[0], "episode_01")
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
        folder = safe_slug(str(data.get("folder") or "episode_01"), "episode_01")
        jkey = f"{client}/{folder}"
        py = sys.executable

        if parsed.path == "/api/jobs/cancel":
            self._send_json({"ok": JM.cancel(str(data.get("id") or ""))})
            return

        if parsed.path == "/api/client/init":
            args = [py, str(SRC / "agency" / "brand_kit.py"), "init", client,
                    "--name", str(data.get("name") or client),
                    "--preset", str(data.get("preset") or "general_clean"),
                    "--accent", str(data.get("accent") or "#2563eb"),
                    "--cta", str(data.get("cta") or "LEARN MORE")]
            p = subprocess.run(args, capture_output=True, text=True)
            self._send_json({"ok": p.returncode == 0, "client": client, "log": (p.stdout + p.stderr).strip()}, 200 if p.returncode == 0 else 500)
            return

        if parsed.path == "/api/project/init":
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            self._send_json({"ok": True, "client": proj.client, "folder": proj.project, "raw_dir": str(proj.raw_dir)})
            return

        if parsed.path == "/api/install-dep":
            dep = str(data.get("dep") or "all").strip()
            req_map = {
                "core": ["requirements-core.txt"],
                "faster_whisper": ["requirements-transcribe.txt"],
                "rembg": ["requirements-cutout.txt"],
                "librosa": ["requirements-audio.txt"],
                "all": ["requirements-core.txt", "requirements-transcribe.txt", "requirements-cutout.txt", "requirements-audio.txt"],
            }
            if dep not in req_map:
                self._send_json({"error": f"Unknown tool group '{dep}'."}, 400)
                return
            ikey = f"system/install_{dep}"
            if JM.has_active(ikey):
                self._send_json({"error": f"Already installing '{dep}'."}, 409)
                return
            req_files = [str(ROOT / r) for r in req_map[dep] if (ROOT / r).exists()]

            def _run_inst(jid_: str) -> None:
                all_ok = True
                for rf in req_files:
                    ok, _ = JM.run_cmd(jid_, [py, "-m", "pip", "install", "-r", rf], stage=f"Installing {Path(rf).stem}")
                    if not ok:
                        all_ok = False
                if dep in ("core", "all") and (ROOT / "src" / "core" / "download_assets.py").exists():
                    JM.run_cmd(jid_, [py, str(ROOT / "src" / "core" / "download_assets.py"), "--minimal"], stage="Fetching free CC0 models")
                JM.update(jid_, status="done" if all_ok else "error",
                          stage="Installed & Ready" if all_ok else "Install had warnings",
                          progress=100 if all_ok else 0)

            jid = JM.enqueue(ikey, f"Install {dep}", "system", dep, _run_inst)
            self._send_json({"ok": True, "job_id": jid, "dep": dep})
            return

        if parsed.path == "/api/create-icon":
            if os.name != "nt":
                self._send_json({"error": "Desktop shortcut helper is Windows-only right now."}, 400)
                return
            ps1 = ROOT / "install" / "create_desktop_icon.ps1"
            p = subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps1)], capture_output=True, text=True)
            self._send_json({"ok": p.returncode == 0, "log": (p.stdout + p.stderr).strip()}, 200 if p.returncode == 0 else 500)
            return

        if parsed.path == "/api/open-folder":
            proj = resolve_project(folder, client=client, must_exist=False)
            which = str(data.get("which") or "raw").lower()
            if which in ("deliveries", "edited"):
                target = proj.deliveries_dir
            elif which == "ads":
                target = proj.deliveries_dir / "ads"
            elif which == "thumbs":
                target = proj.deliveries_dir / "thumbnails"
            elif which == "client":
                target = proj.client_dir
            else:
                target = proj.raw_dir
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
                cmd = [py, str(SRC / "audio" / "audio_repair.py"), "--input", src_v, "--out", str(out_p),
                       "--repair-preset", str(data.get("preset") or "all_auto"),
                       "--target-lufs", str(float(data.get("target_lufs") or -14.0))]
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


def _auto_install_missing_on_boot() -> None:
    """Automatically queue installation of any missing module packages once on server boot."""
    deps = _probe_deps()
    req_for = {
        "faster_whisper": "requirements-transcribe.txt",
        "rembg": "requirements-cutout.txt",
        "librosa": "requirements-audio.txt",
    }
    missing = [req for mod, req in req_for.items() if not deps.get(mod) and (ROOT / req).exists()]
    if not missing:
        return
    ikey = "system/auto_install_all"
    if JM.has_active(ikey):
        return
    py = sys.executable

    def _run_all(jid_: str) -> None:
        all_ok = True
        for i, req in enumerate(missing, 1):
            rf = str(ROOT / req)
            ok, _ = JM.run_cmd(jid_, [py, "-m", "pip", "install", "-r", rf], stage=f"Auto-installing {req} ({i}/{len(missing)})")
            if not ok:
                all_ok = False
        JM.update(jid_, status="done" if all_ok else "error",
                  stage="All modules ready" if all_ok else "Some installs failed",
                  progress=100 if all_ok else 0)

    JM.enqueue(ikey, "Auto-install missing modules", "system", "all_modules", _run_all)


def main() -> None:
    no_auto = "--no-auto-install" in sys.argv
    port_args = [a for a in sys.argv[1:] if a.isdigit()]
    port = int(port_args[0]) if port_args else 8765
    if not no_auto:
        _auto_install_missing_on_boot()
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Open Video Studio v5.5.0 running at http://127.0.0.1:{port} (max upload: {MAX_UPLOAD_MB} MB)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
