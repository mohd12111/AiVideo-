#!/usr/bin/env python3
"""
Open Video Studio v8.6 — Local Upload, Preview, Export & Quotation Dashboard.

Strictly loopback-only (127.0.0.1), zero npm/React build, zero third-party deps,
and ZERO in-browser video editing / rendering / shell-execution endpoints!

What it DOES:
  - Create/browse clients & episodes inside canonical `clients/` layout
  - Upload raw video(s), B-roll, script.txt & brief.json (non-destructive)
  - Read-only view of pre_edit_plan.json, STORYBOARD.md, STORYBOARD_FRAMES.jpg,
    STORYBOARD_REVIEW.html, FINISHING_QC.md & HUMAN_REALISM_REPORT.md
  - Stream versioned previews (*_PREVIEW_WM.mp4) & final exports (*_FINAL.mp4)
    with HTTP 206 Partial Content byte-range seeking
  - Browse/download multi_export/, thumbnails/, publish_pack/ & QA sheets
  - Generate printable A4/PDF client quotations (INR / USD, GST, add-ons, discounts)
  - Copy ready-to-run `python ovs.py plan / revise / blueprint / produce` commands

Usage:
  python ovs.py dashboard [--port 8765] [--no-browser]
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import sys
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

def _workspace_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "out" and (exe_dir.parent / "ovs.py").exists():
            return exe_dir.parent
        return exe_dir
    return Path(__file__).resolve().parents[2]


ROOT = _workspace_root()
if getattr(sys, "frozen", False):
    STATIC_DIR = Path(getattr(sys, "_MEIPASS", ROOT)) / "src" / "dashboard" / "static"
else:
    STATIC_DIR = Path(__file__).resolve().parent / "static"
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "agency"))
sys.path.insert(0, str(ROOT / "src" / "desktop"))

sys.path.insert(0, str(ROOT / "src" / "planning"))
import story_review
import plan_music
import brand_kit  # noqa: E402
from paths import CLIENTS_DIR, resolve_project, safe_slug  # noqa: E402
import quotation_maker  # noqa: E402
import wizard  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
TEXT_EXTS = {".md", ".txt", ".json", ".srt", ".vtt", ".html"}
UPLOAD_EXTS = VIDEO_EXTS | IMAGE_EXTS | {".txt", ".json", ".wav", ".mp3", ".m4a"}


def _clients_root(override: Path | None = None) -> Path:
    if override is not None:
        return override.resolve()
    if getattr(sys, "frozen", False):
        return (ROOT / "clients").resolve()
    return CLIENTS_DIR.resolve()


def _safe_child(base: Path, rel_path: str) -> Path | None:
    """Resolve `rel_path` strictly inside `base`; return None on traversal or escape."""
    cleaned = urllib.parse.unquote(rel_path or "").replace("\\", "/").lstrip("/")
    if not cleaned or "\x00" in cleaned:
        return None
    parts = [p for p in cleaned.split("/") if p]
    if any(p in (".", "..") for p in parts):
        return None
    base_r = base.resolve()
    cand = (base_r / Path(*parts)).resolve()
    try:
        cand.relative_to(base_r)
        return cand
    except ValueError:
        return None


def _media_url(c_root: Path, client: str, target: Path) -> str:
    try:
        rel = target.resolve().relative_to((c_root / client).resolve()).as_posix()
        return f"/media/{urllib.parse.quote(client)}/{urllib.parse.quote(rel)}"
    except ValueError:
        return ""


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists() or not path.is_file():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _read_text_safe(path: Path, max_chars: int = 16000) -> str:
    if not path.exists() or not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")[:max_chars]
    except Exception:
        return ""


def _unique_dest(folder: Path, filename: str) -> Path:
    """Never overwrite an existing uploaded file — append `_2`, `_3`, ... cleanly."""
    folder.mkdir(parents=True, exist_ok=True)
    raw = Path(filename).name
    stem = re.sub(r"[^a-zA-Z0-9_\-.]", "_", Path(raw).stem).strip("._") or "upload"
    ext = Path(raw).suffix.lower()
    cand = folder / f"{stem}{ext}"
    idx = 2
    while cand.exists():
        cand = folder / f"{stem}_{idx}{ext}"
        idx += 1
    return cand


def _leads_path(c_root: Path) -> Path:
    return c_root / ".leads.json"


def _read_leads(c_root: Path) -> list[dict[str, Any]]:
    p = _leads_path(c_root)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_leads(c_root: Path, leads: list[dict[str, Any]]) -> None:
    p = _leads_path(c_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(leads, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def list_clients_data(c_root: Path) -> list[dict[str, Any]]:
    if not c_root.exists():
        return []
    out: list[dict[str, Any]] = []
    for d in sorted(p for p in c_root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        brand = _read_json_safe(d / "brand.json")
        taste = _read_json_safe(d / "taste_memory.json")
        raw_root = d / "01_raw_uploads"
        ep_count = sum(1 for x in raw_root.iterdir() if x.is_dir()) if raw_root.exists() else 0
        out.append({
            "slug": d.name,
            "name": str(brand.get("business_name") or d.name.replace("_", " ").title()),
            "brand_color": str(brand.get("brand_color") or "#2563eb"),
            "contact_person": str(brand.get("contact_person") or ""),
            "email": str(brand.get("email") or ""),
            "phone": str(brand.get("phone") or ""),
            "industry": str(brand.get("industry") or ""),
            "episodes": ep_count,
            "taste_approvals": int(taste.get("approved_plans") or 0),
        })
    return out


def _collect_episode_manifest(c_root: Path, client: str, episode: str) -> dict[str, Any]:
    cdir = c_root / safe_slug(client)
    ep = safe_slug(episode, "episode_01")
    raw_dir = cdir / "01_raw_uploads" / ep
    ws = cdir / "02_auto_workspace"
    analysis_dir = ws / "analysis_and_scripts" / ep
    merged_dir = ws / "merged_rough_cuts" / ep
    previews_dir = ws / "previews" / ep
    deliv_dir = cdir / "03_final_deliveries" / ep
    broll_dir = cdir / "assets" / "broll"

    def _list_files(folder: Path, exts: set[str], recursive: bool = False) -> list[dict[str, Any]]:
        if not folder.exists():
            return []
        it = folder.rglob("*") if recursive else folder.iterdir()
        items = []
        for f in sorted(it, key=lambda p: p.name, reverse=True):
            if f.is_file() and f.suffix.lower() in exts:
                items.append({
                    "name": f.name,
                    "size_bytes": f.stat().st_size,
                    "url": _media_url(c_root, cdir.name, f),
                    "path": f.relative_to(ROOT).as_posix() if f.resolve().is_relative_to(ROOT.resolve()) else str(f),
                })
        return items

    raw_videos = _list_files(raw_dir, VIDEO_EXTS, recursive=True)
    # Episode-scoped B-roll only (never mix other episodes' or global shared pool files!)
    ep_broll_dir = broll_dir / ep
    scene_video_dir = ws / "project_scenes" / ep / "assets" / "video"
    broll_files = _list_files(ep_broll_dir, VIDEO_EXTS | IMAGE_EXTS, recursive=True)
    seen_broll_urls = {b["url"] for b in broll_files}
    if scene_video_dir.exists():
        for sf in _list_files(scene_video_dir, VIDEO_EXTS, recursive=True):
            if sf["url"] not in seen_broll_urls:
                broll_files.append(sf)
                seen_broll_urls.add(sf["url"])
    previews = _list_files(previews_dir, VIDEO_EXTS, recursive=True)
    # Also check flat previews dir for legacy naming `{ep}*`
    flat_prev = ws / "previews"
    if flat_prev.exists():
        for f in sorted(flat_prev.iterdir(), reverse=True):
            if f.is_file() and f.suffix.lower() in VIDEO_EXTS and f.name.startswith(ep):
                previews.append({"name": f.name, "size_bytes": f.stat().st_size, "url": _media_url(c_root, cdir.name, f), "path": str(f)})
    finals = _list_files(deliv_dir, VIDEO_EXTS, recursive=False)
    multi_exports = _list_files(deliv_dir / "multi_export", VIDEO_EXTS, recursive=True)
    thumbs = _list_files(deliv_dir / "thumbnails", IMAGE_EXTS, recursive=True)
    # Also include thumbnail images saved directly inside 03_final_deliveries/<ep>/ (e.g. *_THUMB_4K.jpg)
    seen_thumb_urls = {t["url"] for t in thumbs}
    for t_root in _list_files(deliv_dir, IMAGE_EXTS, recursive=False):
        if t_root["url"] not in seen_thumb_urls:
            thumbs.append(t_root)
    publish_files = _list_files(deliv_dir / "publish_pack", TEXT_EXTS, recursive=True)
    cuts = _list_files(merged_dir, VIDEO_EXTS, recursive=True)

    plan_json_p = analysis_dir / "pre_edit_plan.json"
    plan = _read_json_safe(plan_json_p)
    audio = (plan.get("settings") or {}).get("audio") or {}
    track_url = ""
    track_error = ""
    auto_track = bool(audio.get("music_automatic") or not audio.get("music_track"))
    try:
        track = plan_music.resolve(audio, plan.get("prompt"), cdir) if audio else None
    except (OSError, ValueError) as exc:
        track = None
        track_error = str(exc) if isinstance(exc, ValueError) else "Music file unavailable."
    if track:
        library = (ROOT / "assets" / "audio" / "music").resolve()
        if track.resolve().parent == library:
            track_url = "/api/music-preview/" + urllib.parse.quote(track.name)
        else:
            track_url = _media_url(c_root, cdir.name, track)
    plan_md = _read_text_safe(analysis_dir / "PRE_EDIT_PLAN.md")
    storyboard_md = _read_text_safe(analysis_dir / "STORYBOARD.md")
    qc_md = _read_text_safe(analysis_dir / "FINISHING_QC.md")
    hr_md = _read_text_safe(analysis_dir / "HUMAN_REALISM_REPORT.md")
    sb_sheet = analysis_dir / "STORYBOARD_FRAMES.jpg"
    sb_review = analysis_dir / "STORYBOARD_REVIEW.html"

    qa_sheets: list[dict[str, Any]] = []
    cine_overlays: list[dict[str, Any]] = []
    if analysis_dir.exists():
        for f in sorted(analysis_dir.rglob("*"), reverse=True):
            if not f.is_file():
                continue
            if f.name.endswith("_QA_SHEET.jpg"):
                qa_sheets.append({"name": f.name, "url": _media_url(c_root, cdir.name, f)})
            elif f.name == "CINE_SCORE_OVERLAY.png":
                cine_overlays.append({"name": f"{f.parent.name}/{f.name}", "url": _media_url(c_root, cdir.name, f)})

    if finals:
        status = "FINAL"
    elif previews:
        status = "PREVIEW"
    elif plan.get("status") == "approved":
        status = "APPROVED"
    elif plan:
        status = "PLANNED"
    elif raw_videos:
        status = "RAW"
    else:
        status = "EMPTY"

    # Extract latest version integer from previews/finals/cuts/plan
    ver_nums = [int(plan.get("plan_version") or 0)]
    for lst in (finals, previews, cuts):
        for item in lst:
            m = re.search(r"_v(\d+)", item["name"], re.I)
            if m:
                ver_nums.append(int(m.group(1)))
    latest_ver = max(ver_nums) if ver_nums else 0

    first_raw = f"clients/{cdir.name}/01_raw_uploads/{ep}/{raw_videos[0]['name']}" if raw_videos else f"clients/{cdir.name}/01_raw_uploads/{ep}/raw.mp4"
    plan_rel = f"clients/{cdir.name}/02_auto_workspace/analysis_and_scripts/{ep}/pre_edit_plan.json"
    final_rel = f"clients/{cdir.name}/03_final_deliveries/{ep}/{finals[0]['name']}" if finals else f"clients/{cdir.name}/03_final_deliveries/{ep}/final.mp4"
    deliv_rel = f"clients/{cdir.name}/03_final_deliveries/{ep}"
    commands = [
        {"label": "1. Analyze & Build Plan + Storyboard", "cmd": f'python ovs.py plan --video "{first_raw}" --prompt "Clean modern explainer"'},
        {"label": "2. Revise Plan at Timestamp", "cmd": f'python ovs.py revise --plan "{plan_rel}" --note "at 0:08 calm the zoom and use dissolve" --approve'},
        {"label": "3A. Bespoke Expert Render (HyperFrames)", "cmd": f'python ovs.py blueprint --video "{first_raw}" --plan "{plan_rel}"'},
        {"label": "3B. Fast Rough-Cut Preview (FFmpeg)", "cmd": f'python ovs.py produce --video "{first_raw}" --plan "{plan_rel}" --mode preview'},
        {"label": "4. Multi-Aspect Exports + A/B Hooks", "cmd": f'python ovs.py multi-export --video "{final_rel}" --plan "{plan_rel}" --out-dir "{deliv_rel}/multi_export"'},
        {"label": "5. Publish Pack (SRT/VTT/Chapters/Copy)", "cmd": f'python ovs.py publish-pack --plan "{plan_rel}" --out-dir "{deliv_rel}/publish_pack"'},
    ]

    brief = _read_json_safe(raw_dir / "brief.json")
    return {
        "client": cdir.name,
        "episode": ep,
        "status": status,
        "latest_version": latest_ver,
        "prompt": str(brief.get("prompt") or plan.get("prompt") or ""),
        "scores": {
            "hook_score": (plan.get("retention") or {}).get("hook_score"),
            "human_realism_score": (plan.get("human_realism") or {}).get("human_realism_score"),
            "qc_overall": (plan.get("finishing_qc") or {}).get("overall"),
            "plan_status": plan.get("status", ""),
        },
        "raw_videos": raw_videos,
        "broll_files": broll_files,
        "previews": previews,
        "finals": finals,
        "cuts": cuts,
        "multi_exports": multi_exports,
        "thumbnails": thumbs,
        "publish_pack": publish_files,
        "qa_sheets": qa_sheets,
        "cine_overlays": cine_overlays,
        "artifacts": {
            "plan_md": plan_md,
            "storyboard_md": storyboard_md,
            "finishing_qc_md": qc_md,
            "human_realism_md": hr_md,
            "storyboard_sheet_url": _media_url(c_root, cdir.name, sb_sheet) if sb_sheet.exists() else "",
            "storyboard_review_url": _media_url(c_root, cdir.name, sb_review) if sb_review.exists() else "",
            "plan_summary": {
                "editorial_review": story_review.review(plan),
                "music": {
                    "mode": audio.get("music_mode"),
                    "name": track.name if track else "",
                    "error": track_error,
                    "automatic": auto_track,
                    "url": track_url,
                    "gap": audio.get("music_gap_db"),
                    "bpm": ((plan.get("sound_design") or {}).get("music_bar_sync") or {}).get("bpm"),
                },
                "sfx_enabled": audio.get("sfx_enabled"),
                "status": str(plan.get("status") or ""),
                "version": plan.get("plan_version"),
                "captions": (plan.get("settings") or {}).get("captions") or {},
                "camera": (plan.get("settings") or {}).get("camera_and_focus") or {},
                "transitions": (plan.get("settings") or {}).get("transitions") or {},
                "export": (plan.get("settings") or {}).get("export") or {},
                "storyboard": list(plan.get("storyboard") or []),
            } if plan else None,
        },
        "commands": commands,
    }


def list_projects_data(c_root: Path, client: str) -> list[dict[str, Any]]:
    cdir = c_root / safe_slug(client)
    if not cdir.exists():
        return []
    eps: set[str] = set()
    for rel in ("01_raw_uploads", "02_auto_workspace/analysis_and_scripts", "03_final_deliveries"):
        p = cdir / rel
        if p.exists():
            for d in p.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    eps.add(d.name)
    out = []
    for ep in sorted(eps):
        m = _collect_episode_manifest(c_root, cdir.name, ep)
        out.append({
            "episode": ep,
            "status": m["status"],
            "latest_version": m["latest_version"],
            "raw_count": len(m["raw_videos"]),
            "preview_count": len(m["previews"]),
            "final_count": len(m["finals"]),
            "scores": m["scores"],
        })
    out.sort(key=lambda x: (-(x["final_count"] * 100 + x["preview_count"] * 10 + x["raw_count"]), x["episode"]))
    return out


def collect_recent_edits(c_root: Path, limit: int = 16) -> list[dict[str, Any]]:
    """Return newest edited FINAL & PREVIEW videos across all clients."""
    import datetime as _dt
    items: list[tuple[float, dict[str, Any]]] = []
    if not c_root.exists():
        return []
    for cdir in c_root.iterdir():
        if not cdir.is_dir() or cdir.name.startswith("."):
            continue
        brand = _read_json_safe(cdir / "brand.json")
        cname = str(brand.get("business_name") or cdir.name.replace("_", " ").title())
        scans = [
            ("FINAL", cdir / "03_final_deliveries"),
            ("PREVIEW", cdir / "02_auto_workspace" / "previews"),
        ]
        for kind, folder in scans:
            if not folder.exists():
                continue
            for f in folder.rglob("*"):
                if not f.is_file() or f.suffix.lower() not in VIDEO_EXTS:
                    continue
                if "_OLD_" in f.name.upper():
                    continue
                st = f.stat()
                rel_parts = f.relative_to(folder).parts
                ep = rel_parts[0] if len(rel_parts) > 1 else ""
                items.append((
                    st.st_mtime,
                    {
                        "client": cdir.name,
                        "client_name": cname,
                        "episode": ep,
                        "name": f.name,
                        "kind": kind,
                        "size_bytes": st.st_size,
                        "modified": _dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                        "url": _media_url(c_root, cdir.name, f),
                    },
                ))
    items.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in items[:limit]]


def collect_pipeline_board(c_root: Path) -> list[dict[str, Any]]:
    """Return all client projects grouped with stage status for the Pipeline view."""
    rows: list[dict[str, Any]] = []
    for c in list_clients_data(c_root):
        for p in list_projects_data(c_root, c["slug"]):
            if p["status"] == "EMPTY" and p["raw_count"] == 0 and p["preview_count"] == 0 and p["final_count"] == 0:
                continue
            rows.append({
                "client": c["slug"],
                "client_name": c["name"],
                "brand_color": c["brand_color"],
                **p,
            })
    return rows


def _find_studio_logo(c_root: Path) -> Path | None:
    if c_root.exists():
        for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
            cand = c_root / f".studio_logo{ext}"
            if cand.exists() and cand.is_file():
                return cand
    fallback = wizard.ASSETS_DIR / "ovs_icon.png"
    return fallback if fallback.exists() else None


def make_handler(c_root: Path):
    class DashboardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: Any, status: int = 200) -> None:
            raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, path: Path, as_download: bool = False) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "Not found"}, 404)
                return
            size = path.stat().st_size
            ctype, _ = mimetypes.guess_type(str(path))
            ctype = ctype or "application/octet-stream"
            disp_name = re.sub(r'[^a-zA-Z0-9._\- ]', "_", path.name)
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes=") and not as_download:
                m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
                if m:
                    start = int(m.group(1)) if m.group(1) else 0
                    end = int(m.group(2)) if m.group(2) else size - 1
                    end = min(end, size - 1)
                    if start > end or start >= size:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.end_headers()
                        return
                    length = end - start + 1
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(length))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    with path.open("rb") as fh:
                        fh.seek(start)
                        rem = length
                        while rem > 0:
                            chunk = fh.read(min(65536, rem))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            rem -= len(chunk)
                    return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            if as_download:
                self.send_header("Content-Disposition", f'attachment; filename="{disp_name}"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with path.open("rb") as fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or "0")
            return self.rfile.read(length) if length > 0 else b""

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path.startswith("/api/music-preview/"):
                library = (ROOT / "assets" / "audio" / "music").resolve()
                name = urllib.parse.unquote(path.removeprefix("/api/music-preview/"))
                candidate = (library / name).resolve()
                if (candidate.parent == library and candidate.name == name
                        and candidate.suffix.lower() in {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac"}
                        and candidate.is_file()):
                    self._send_file(candidate)
                else:
                    self.send_error(404)
                return

            if path in ("/", "/index.html"):
                raw = (STATIC_DIR / "index.html").read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store, must-revalidate")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(raw)
                return
            if path in ("/favicon.ico", "/assets/ovs_icon.png"):
                icon_p = wizard.ASSETS_DIR / ("ovs_icon.ico" if path.endswith(".ico") else "ovs_icon.png")
                if icon_p.exists():
                    self._send_file(icon_p)
                else:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                return
            if path == "/api/studio-logo":
                lp = _find_studio_logo(c_root)
                if lp:
                    self._send_file(lp)
                else:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                return
            if path == "/api/recent-edits":
                self._send_json({"videos": collect_recent_edits(c_root)})
                return
            if path == "/api/pipeline":
                self._send_json({"items": collect_pipeline_board(c_root)})
                return
            if path == "/api/health":
                self._send_json({"ok": True, "mode": "read_only_intake_delivery_and_quotes", "editing_endpoints": False})
                return
            if path == "/api/wizard/status":
                self._send_json(wizard.get_system_status())
                return
            if path == "/api/wizard/job":
                self._send_json(wizard.get_job_status())
                return
            if path == "/api/network":
                import socket as _sock
                ip = "127.0.0.1"
                try:
                    with _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM) as s:
                        s.connect(("8.8.8.8", 80))
                        ip = s.getsockname()[0]
                except Exception:
                    try:
                        ip = _sock.gethostbyname(_sock.gethostname())
                    except Exception:
                        pass
                bind_host, bind_port = self.server.server_address[:2]
                lan_enabled = bind_host == "0.0.0.0"
                self._send_json({
                    "host": bind_host,
                    "port": bind_port,
                    "lan_ip": ip,
                    "lan_enabled": lan_enabled,
                    "local_url": f"http://127.0.0.1:{bind_port}",
                    "mobile_url": f"http://{ip}:{bind_port}" if lan_enabled else "",
                })
                return
            if path == "/api/settings":
                self._send_json(wizard.get_studio_settings())
                return
            if path == "/api/settings/check-updates":
                self._send_json(wizard.check_for_updates())
                return
            if path == "/api/leads":
                self._send_json({"leads": _read_leads(c_root)})
                return
            if path == "/api/pricing":
                self._send_json(quotation_maker.get_pricing_catalog())
                return
            if path == "/api/clients":
                self._send_json({"clients": list_clients_data(c_root)})
                return

            if path == "/api/avatar/kaggle/status":
                sys.path.insert(0, str(ROOT / "src" / "avatar"))
                import kaggle_runner  # noqa: E402
                self._send_json({"auth": kaggle_runner.get_kaggle_auth(), "job": kaggle_runner.get_job_status()})
                return
            # /api/clients/<client>/avatar
            m_av = re.fullmatch(r"/api/clients/([^/]+)/avatar", path)
            if m_av:
                c_slug = safe_slug(urllib.parse.unquote(m_av.group(1)))
                c_dir = _safe_child(c_root, c_slug)
                if c_dir is None:
                    self._send_json({"error": "Forbidden"}, 403)
                    return
                av_dir = c_dir / "assets" / "avatar"
                photos = []
                voices = []
                if (av_dir / "photos").exists():
                    for f in sorted((av_dir / "photos").iterdir()):
                        if f.is_file() and f.suffix.lower() in IMAGE_EXTS:
                            photos.append({"name": f.name, "size_bytes": f.stat().st_size, "url": _media_url(c_root, c_slug, f)})
                if (av_dir / "voice").exists():
                    for f in sorted((av_dir / "voice").iterdir()):
                        if f.is_file() and f.suffix.lower() in {".wav", ".mp3", ".m4a", ".flac", ".ogg"}:
                            voices.append({"name": f.name, "size_bytes": f.stat().st_size, "url": _media_url(c_root, c_slug, f)})
                nbs = []
                if (av_dir / "notebooks").exists():
                    for f in sorted((av_dir / "notebooks").rglob("*.ipynb"), key=lambda p: p.stat().st_mtime, reverse=True):
                        nbs.append({"name": f.name, "episode": f.parent.name, "url": _media_url(c_root, c_slug, f)})
                self._send_json({"client": c_slug, "photos": photos, "voices": voices, "notebooks": nbs})
                return

            # /api/clients/<client>/profile
            m_prof = re.fullmatch(r"/api/clients/([^/]+)/profile", path)
            if m_prof:
                slug = safe_slug(urllib.parse.unquote(m_prof.group(1)))
                cdir = _safe_child(c_root, slug)
                if cdir is None or not cdir.exists():
                    self._send_json({"error": "Client not found"}, 404)
                    return
                brand = _read_json_safe(cdir / "brand.json")
                taste = _read_json_safe(cdir / "taste_memory.json")
                projects = list_projects_data(c_root, slug)
                qdir = cdir / "02_auto_workspace" / "quotes"
                quote_count = len(list(qdir.glob("quote_v*.json"))) if qdir.exists() else 0
                self._send_json({
                    "slug": slug,
                    "business_name": str(brand.get("business_name") or slug.replace("_", " ").title()),
                    "contact_person": str(brand.get("contact_person") or ""),
                    "email": str(brand.get("email") or ""),
                    "phone": str(brand.get("phone") or ""),
                    "website": str(brand.get("website") or ""),
                    "industry": str(brand.get("industry") or ""),
                    "brand_color": str(brand.get("brand_color") or "#2563eb"),
                    "default_cta": str(brand.get("default_cta") or "Contact us"),
                    "socials": str(brand.get("socials") or ""),
                    "notes": str(brand.get("notes") or ""),
                    "folder_path": str(cdir),
                    "episodes_count": len(projects),
                    "finals_count": sum(1 for x in projects if x["final_count"] > 0),
                    "quotes_count": quote_count,
                    "taste_approvals": int(taste.get("approved_plans") or 0),
                    "projects": projects,
                })
                return

            # /api/clients/<client>/quotes
            m_q = re.fullmatch(r"/api/clients/([^/]+)/quotes", path)
            if m_q:
                client = safe_slug(urllib.parse.unquote(m_q.group(1)))
                qdir = c_root / client / "02_auto_workspace" / "quotes"
                quotes = []
                if qdir.exists():
                    for f in sorted(qdir.glob("quote_v*.json"), reverse=True):
                        qd = _read_json_safe(f)
                        if qd:
                            hp = qdir / f"{f.stem}.html"
                            qd["html_url"] = _media_url(c_root, client, hp) if hp.exists() else ""
                            quotes.append(qd)
                self._send_json({"quotes": quotes})
                return

            # /api/clients/<client>/projects
            m_p = re.fullmatch(r"/api/clients/([^/]+)/projects", path)
            if m_p:
                client = urllib.parse.unquote(m_p.group(1))
                self._send_json({"client": safe_slug(client), "projects": list_projects_data(c_root, client)})
                return

            # /api/clients/<client>/projects/<ep>
            m_e = re.fullmatch(r"/api/clients/([^/]+)/projects/([^/]+)", path)
            if m_e:
                client = urllib.parse.unquote(m_e.group(1))
                ep = urllib.parse.unquote(m_e.group(2))
                self._send_json(_collect_episode_manifest(c_root, client, ep))
                return

            # /media/<client>/<rel...>
            if path.startswith("/media/"):
                raw_rest = path[len("/media/"):]
                if "/" not in raw_rest:
                    self._send_json({"error": "Invalid media path"}, 400)
                    return
                c_part, rel_part = raw_rest.split("/", 1)
                c_slug = safe_slug(urllib.parse.unquote(c_part))
                c_dir = _safe_child(c_root, c_slug)
                if c_dir is None:
                    self._send_json({"error": "Forbidden"}, 403)
                    return
                target = _safe_child(c_dir, rel_part)
                if target is None:
                    self._send_json({"error": "Forbidden path traversal"}, 403)
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                as_dl = qs.get("download", ["0"])[0] in ("1", "true", "yes")
                self._send_file(target, as_download=as_dl)
                return

            self._send_json({"error": "Not found"}, 404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            # Installation & Setup Wizard endpoints (no video editing)
            if path == "/api/wizard/install":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    bundles = [str(x) for x in (data.get("bundles") or [])]
                    dl_models = bool(data.get("download_models"))
                    res = wizard.start_install_job(bundles, download_models=dl_models)
                    self._send_json(res, 202 if res.get("ok") else 409)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/wizard/shortcut":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    res = wizard.create_shortcuts(
                        desktop=bool(data.get("desktop", True)),
                        start_menu=bool(data.get("start_menu", False)),
                    )
                    self._send_json(res, 200 if res.get("ok") else 500)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/wizard/complete":
                wizard.save_wizard_state({"desktop_wizard_completed": True})
                self._send_json({"ok": True, "wizard_completed": True})
                return

            # Upload custom studio logo (stored in gitignored clients/.studio_logo.<ext>)
            if path == "/api/studio-logo":
                raw_name = urllib.parse.unquote(self.headers.get("X-Filename") or "logo.png")
                ext = Path(raw_name).suffix.lower()
                if ext not in {".png", ".jpg", ".jpeg", ".webp", ".svg"}:
                    self._send_json({"error": "Logo must be PNG, JPG, WEBP, or SVG"}, 400)
                    return
                c_root.mkdir(parents=True, exist_ok=True)
                for old_ext in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
                    old_p = c_root / f".studio_logo{old_ext}"
                    if old_p.exists():
                        old_p.unlink()
                dest = c_root / f".studio_logo{ext}"
                dest.write_bytes(self._read_body())
                self._send_json({"ok": True, "url": f"/api/studio-logo?t={int(__import__('time').time())}"}, 201)
                return

            # Save studio settings (profile.local.json)
            if path == "/api/network":
                import socket as _sock
                ip = "127.0.0.1"
                try:
                    with _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM) as s:
                        s.connect(("8.8.8.8", 80))
                        ip = s.getsockname()[0]
                except Exception:
                    try:
                        ip = _sock.gethostbyname(_sock.gethostname())
                    except Exception:
                        pass
                bind_host, bind_port = self.server.server_address[:2]
                lan_enabled = bind_host == "0.0.0.0"
                self._send_json({
                    "host": bind_host,
                    "port": bind_port,
                    "lan_ip": ip,
                    "lan_enabled": lan_enabled,
                    "local_url": f"http://127.0.0.1:{bind_port}",
                    "mobile_url": f"http://{ip}:{bind_port}" if lan_enabled else "",
                })
                return
            if path == "/api/settings":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    self._send_json(wizard.save_studio_settings(data))
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Create a new lead
            if path == "/api/leads":
                import time as _t
                import uuid as _uuid
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    name = str(data.get("name") or "").strip()
                    if not name:
                        self._send_json({"error": "Lead name is required"}, 400)
                        return
                    lead = {
                        "id": f"lead_{_uuid.uuid4().hex[:8]}",
                        "name": name,
                        "company": str(data.get("company") or "").strip(),
                        "email": str(data.get("email") or "").strip(),
                        "phone": str(data.get("phone") or "").strip(),
                        "source": str(data.get("source") or "Direct").strip(),
                        "service": str(data.get("service") or "Reels / Editing").strip(),
                        "budget": str(data.get("budget") or "").strip(),
                        "stage": str(data.get("stage") or "New").strip(),
                        "follow_up": str(data.get("follow_up") or "").strip(),
                        "notes": str(data.get("notes") or "").strip(),
                        "client_slug": "",
                        "created_at": _t.strftime("%Y-%m-%d"),
                    }
                    leads = _read_leads(c_root)
                    leads.insert(0, lead)
                    _write_leads(c_root, leads)
                    self._send_json(lead, 201)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Convert lead -> canonical client folder
            m_lconv = re.fullmatch(r"/api/leads/([^/]+)/convert", path)
            if m_lconv:
                lead_id = urllib.parse.unquote(m_lconv.group(1))
                leads = _read_leads(c_root)
                target_lead = next((x for x in leads if x.get("id") == lead_id), None)
                if not target_lead:
                    self._send_json({"error": "Lead not found"}, 404)
                    return
                label = target_lead.get("company") or target_lead.get("name") or "new_client"
                slug = safe_slug(str(label))
                cdir = _safe_child(c_root, slug)
                if cdir is None:
                    self._send_json({"error": "Invalid client slug"}, 400)
                    return
                brand_kit.ensure_client_tree(cdir, label)
                bp = cdir / "brand.json"
                cur = _read_json_safe(bp)
                cur.update({
                    "business_name": label,
                    "contact_person": target_lead.get("name", ""),
                    "email": target_lead.get("email", ""),
                    "phone": target_lead.get("phone", ""),
                    "industry": target_lead.get("service", ""),
                    "brand_color": cur.get("brand_color") or "#2563eb",
                    "notes": target_lead.get("notes", ""),
                })
                bp.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
                target_lead["stage"] = "Won"
                target_lead["client_slug"] = slug
                _write_leads(c_root, leads)
                self._send_json({"ok": True, "slug": slug, "lead": target_lead}, 201)
                return

            # Create new client folder (canonical layout!)
            if path == "/api/clients":
                try:
                    data = json.loads(self._read_body().decode("utf-8"))
                except Exception:
                    self._send_json({"error": "Invalid JSON"}, 400)
                    return
                slug = safe_slug(str(data.get("slug") or data.get("name") or ""))
                if not slug:
                    self._send_json({"error": "Client name required"}, 400)
                    return
                cdir = _safe_child(c_root, slug)
                if cdir is None:
                    self._send_json({"error": "Invalid client slug"}, 400)
                    return
                brand_kit.ensure_client_tree(cdir, str(data.get("name") or slug))
                (cdir / "assets" / "broll").mkdir(parents=True, exist_ok=True)
                bp = cdir / "brand.json"
                if not bp.exists():
                    bp.write_text(json.dumps({
                        "business_name": str(data.get("name") or slug.replace("_", " ").title()),
                        "brand_color": str(data.get("brand_color") or "#f5c96a"),
                        "default_cta": str(data.get("default_cta") or "Contact us"),
                    }, indent=2) + "\n", encoding="utf-8")
                self._send_json({"ok": True, "slug": slug}, 201)
                return

            # Save one-time Kaggle API token strictly in ~/.kaggle/kaggle.json
            if path == "/api/avatar/kaggle/auth":
                sys.path.insert(0, str(ROOT / "src" / "avatar"))
                import kaggle_runner  # noqa: E402
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    res = kaggle_runner.save_kaggle_auth(str(data.get("username") or ""), str(data.get("key") or ""))
                    self._send_json(res, 200 if res.get("ok") else 400)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # 1-Click Automated Kaggle GPU Run (uploads dataset, runs GPU notebook, downloads clips into Raw!)
            m_avk = re.fullmatch(r"/api/clients/([^/]+)/avatar/run-kaggle", path)
            if m_avk:
                sys.path.insert(0, str(ROOT / "src" / "avatar"))
                import kaggle_runner  # noqa: E402
                try:
                    c_slug = safe_slug(urllib.parse.unquote(m_avk.group(1)))
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    ep_slug = safe_slug(str(data.get("episode") or "episode_01"), "episode_01")
                    script_text = str(data.get("script") or "").strip()
                    if not script_text:
                        self._send_json({"error": "Script text is required"}, 400)
                        return
                    res = kaggle_runner.start_kaggle_job(c_slug, ep_slug, script_text, clients_root=c_root)
                    self._send_json(res, 202 if res.get("ok") else 400)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Build Avatar Timeline + Free Kaggle/Colab Notebooks
            m_avb = re.fullmatch(r"/api/clients/([^/]+)/avatar/build", path)
            if m_avb:
                sys.path.insert(0, str(ROOT / "src" / "avatar"))
                import notebook_builder  # noqa: E402
                import script_director  # noqa: E402
                try:
                    c_slug = safe_slug(urllib.parse.unquote(m_avb.group(1)))
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    ep_slug = safe_slug(str(data.get("episode") or "episode_01"), "episode_01")
                    script_text = str(data.get("script") or "").strip()
                    if not script_text:
                        self._send_json({"error": "Script text is required"}, 400)
                        return
                    c_dir = _safe_child(c_root, c_slug)
                    if c_dir is None:
                        self._send_json({"error": "Forbidden"}, 403)
                        return
                    out_dir = c_dir / "assets" / "avatar" / "notebooks" / ep_slug
                    out_dir.mkdir(parents=True, exist_ok=True)
                    (out_dir / "avatar_script.txt").write_text(script_text, encoding="utf-8")
                    timeline = script_director.direct_script(script_text, c_slug, ep_slug)
                    script_director.save_timeline(timeline, out_dir)
                    k_path = notebook_builder.save_notebook(timeline, out_dir / f"ovs_avatar_{ep_slug}_kaggle.ipynb", platform="kaggle")
                    c_path = notebook_builder.save_notebook(timeline, out_dir / f"ovs_avatar_{ep_slug}_colab.ipynb", platform="colab")
                    self._send_json({
                        "ok": True,
                        "timeline": timeline,
                        "kaggle_url": _media_url(c_root, c_slug, k_path),
                        "kaggle_name": k_path.name,
                        "colab_url": _media_url(c_root, c_slug, c_path),
                        "colab_name": c_path.name,
                        "director_md_url": _media_url(c_root, c_slug, out_dir / "AVATAR_DIRECTOR_SHEET.md"),
                    }, 201)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Upload raw video / B-roll / script / brief (non-destructive!)
            m_up = re.fullmatch(r"/api/clients/([^/]+)/projects/([^/]+)/upload", path)
            if m_up:
                c_slug = safe_slug(urllib.parse.unquote(m_up.group(1)))
                ep_slug = safe_slug(urllib.parse.unquote(m_up.group(2)), "episode_01")
                raw_name = urllib.parse.unquote(self.headers.get("X-Filename") or "upload.mp4")
                target_kind = (self.headers.get("X-Target") or "raw").strip().lower()
                ext = Path(raw_name).suffix.lower()
                if ext not in UPLOAD_EXTS:
                    self._send_json({"error": f"Unsupported file type: {ext}"}, 400)
                    return
                cdir = _safe_child(c_root, c_slug)
                if cdir is None:
                    self._send_json({"error": "Forbidden"}, 403)
                    return
                brand_kit.ensure_client_tree(cdir, c_slug)
                if target_kind == "broll":
                    dest_dir = cdir / "assets" / "broll" / ep_slug
                elif target_kind == "thumbnail":
                    dest_dir = cdir / "03_final_deliveries" / ep_slug / "thumbnails"
                elif target_kind == "avatar_photo":
                    dest_dir = cdir / "assets" / "avatar" / "photos"
                elif target_kind == "avatar_voice":
                    dest_dir = cdir / "assets" / "avatar" / "voice"
                else:
                    dest_dir = cdir / "01_raw_uploads" / ep_slug
                dest = _unique_dest(dest_dir, raw_name)
                length = int(self.headers.get("Content-Length") or "0")
                written = 0
                with dest.open("wb") as fh:
                    rem = length
                    while rem > 0:
                        chunk = self.rfile.read(min(65536, rem))
                        if not chunk:
                            break
                        fh.write(chunk)
                        written += len(chunk)
                        rem -= len(chunk)
                prompt_note = urllib.parse.unquote(self.headers.get("X-Prompt") or "").strip()
                if prompt_note:
                    brief_p = cdir / "01_raw_uploads" / ep_slug / "brief.json"
                    brief_p.parent.mkdir(parents=True, exist_ok=True)
                    brief_data = _read_json_safe(brief_p)
                    brief_data["prompt"] = prompt_note
                    brief_p.write_text(json.dumps(brief_data, indent=2) + "\n", encoding="utf-8")
                self._send_json({
                    "ok": True,
                    "saved_as": dest.name,
                    "size_bytes": written,
                    "target": target_kind,
                    "url": _media_url(c_root, c_slug, dest),
                }, 201)
                return

            # Create printable client quotation (INR / USD, GST, discounts, add-ons)
            if path == "/api/quotes":
                try:
                    data = json.loads(self._read_body().decode("utf-8"))
                    if data.get("create_client") and (data.get("client_name") or data.get("client")):
                        raw_c = str(data.get("client_name") or data.get("client"))
                        c_slug = safe_slug(raw_c)
                        cdir = _safe_child(c_root, c_slug)
                        if cdir is not None:
                            brand_kit.ensure_client_tree(cdir, raw_c)
                            bp = cdir / "brand.json"
                            bcur = _read_json_safe(bp)
                            bcur.setdefault("business_name", raw_c)
                            bcur.setdefault("brand_color", "#2563eb")
                            if data.get("client_contact"):
                                bcur.setdefault("email", str(data.get("client_contact")))
                            bp.write_text(json.dumps(bcur, indent=2) + "\n", encoding="utf-8")
                    else:
                        c_slug = safe_slug(str(data.get("client") or "demo_client"))
                    qdir = _safe_child(c_root, f"{c_slug}/02_auto_workspace/quotes")
                    if qdir is None:
                        self._send_json({"error": "Invalid client slug"}, 400)
                        return
                    q = quotation_maker.build_quotation(
                        client_slug=c_slug,
                        client_name=str(data.get("client_name") or ""),
                        client_contact=str(data.get("client_contact") or ""),
                        seller_name=str(data.get("seller_name") or "Your Video Editing Studio"),
                        seller_contact=str(data.get("seller_contact") or ""),
                        project_title=str(data.get("project_title") or "Video Editing Services"),
                        package_id=str(data.get("package_id") or "reel_pro_bespoke"),
                        qty=int(data.get("qty") or 1),
                        addon_ids=list(data.get("addons") or []),
                        custom_items=list(data.get("custom_items") or []),
                        currency=str(data.get("currency") or "INR"),
                        discount_pct=float(data.get("discount_pct") or 0.0),
                        discount_flat=float(data.get("discount_flat") or 0.0),
                        tax_pct=float(data.get("tax_pct") or 0.0),
                        advance_pct=float(data.get("advance_pct") if data.get("advance_pct") is not None else 50.0),
                        valid_days=int(data.get("valid_days") or 14),
                        notes=str(data.get("notes") or ""),
                        out_dir=qdir,
                        save=True,
                    )
                    q["html_url"] = _media_url(c_root, c_slug, Path(q["artifacts"]["html"]))
                    self._send_json(q, 201)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            # Explicitly NO edit/render endpoints
            self._send_json({"error": "Endpoint not available (read-only intake/delivery/quotation dashboard)"}, 404)

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            # Update client profile (brand.json)
            m_prof = re.fullmatch(r"/api/clients/([^/]+)/profile", path)
            if m_prof:
                slug = safe_slug(urllib.parse.unquote(m_prof.group(1)))
                cdir = _safe_child(c_root, slug)
                if cdir is None or not cdir.exists():
                    self._send_json({"error": "Client not found"}, 404)
                    return
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                except Exception:
                    self._send_json({"error": "Invalid JSON"}, 400)
                    return
                bp = cdir / "brand.json"
                cur = _read_json_safe(bp)
                for k in ("business_name", "contact_person", "email", "phone", "website", "industry", "brand_color", "default_cta", "socials", "notes"):
                    if k in data:
                        cur[k] = str(data[k] or "").strip()
                bp.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                self._send_json({"ok": True, "slug": slug, "profile": cur})
                return

            # Update lead
            m_lead = re.fullmatch(r"/api/leads/([^/]+)", path)
            if m_lead:
                lead_id = urllib.parse.unquote(m_lead.group(1))
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                except Exception:
                    self._send_json({"error": "Invalid JSON"}, 400)
                    return
                leads = _read_leads(c_root)
                found = next((x for x in leads if x.get("id") == lead_id), None)
                if not found:
                    self._send_json({"error": "Lead not found"}, 404)
                    return
                for k in ("name", "company", "email", "phone", "source", "service", "budget", "stage", "follow_up", "notes"):
                    if k in data:
                        found[k] = str(data[k] or "").strip()
                _write_leads(c_root, leads)
                self._send_json({"ok": True, "lead": found})
                return

            # Save studio settings
            if path == "/api/network":
                import socket as _sock
                ip = "127.0.0.1"
                try:
                    with _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM) as s:
                        s.connect(("8.8.8.8", 80))
                        ip = s.getsockname()[0]
                except Exception:
                    try:
                        ip = _sock.gethostbyname(_sock.gethostname())
                    except Exception:
                        pass
                bind_host, bind_port = self.server.server_address[:2]
                lan_enabled = bind_host == "0.0.0.0"
                self._send_json({
                    "host": bind_host,
                    "port": bind_port,
                    "lan_ip": ip,
                    "lan_enabled": lan_enabled,
                    "local_url": f"http://127.0.0.1:{bind_port}",
                    "mobile_url": f"http://{ip}:{bind_port}" if lan_enabled else "",
                })
                return
            if path == "/api/settings":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    self._send_json(wizard.save_studio_settings(data))
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            self._send_json({"error": "Not found"}, 404)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            m_lead = re.fullmatch(r"/api/leads/([^/]+)", path)
            if m_lead:
                lead_id = urllib.parse.unquote(m_lead.group(1))
                leads = _read_leads(c_root)
                new_leads = [x for x in leads if x.get("id") != lead_id]
                if len(new_leads) == len(leads):
                    self._send_json({"error": "Lead not found"}, 404)
                    return
                _write_leads(c_root, new_leads)
                self._send_json({"ok": True})
                return
            # Safe media file deletion strictly inside allowed client media folders
            if path.startswith("/api/clients/") and "/media/" in path:
                rest = path[len("/api/clients/"):]
                c_part, rel_part = rest.split("/media/", 1)
                c_slug = safe_slug(urllib.parse.unquote(c_part))
                c_dir = _safe_child(c_root, c_slug)
                if c_dir is None:
                    self._send_json({"error": "Forbidden"}, 403)
                    return
                rel_decoded = urllib.parse.unquote(rel_part).replace("\\", "/").lstrip("/")
                allowed_prefixes = (
                    "01_raw_uploads/",
                    "02_auto_workspace/previews/",
                    "02_auto_workspace/merged_rough_cuts/",
                    "03_final_deliveries/",
                    "assets/broll/",
                    "assets/avatar/",
                )
                if not rel_decoded.startswith(allowed_prefixes):
                    self._send_json({"error": "Deleting this file type is not permitted"}, 403)
                    return
                target = _safe_child(c_dir, rel_decoded)
                if target is None or not target.exists() or not target.is_file():
                    self._send_json({"error": "File not found"}, 404)
                    return
                target.unlink()
                self._send_json({"ok": True, "deleted": rel_decoded})
                return
            self._send_json({"error": "Not found"}, 404)

    return DashboardHandler


def create_server(host: str = "127.0.0.1", port: int = 8765, clients_dir: Path | None = None) -> ThreadingHTTPServer:
    c_root = _clients_root(clients_dir)
    c_root.mkdir(parents=True, exist_ok=True)
    return ThreadingHTTPServer((host, port), make_handler(c_root))


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.6 — Local Upload, Preview, Export & Quotation Dashboard.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--lan", action="store_true", help="Bind to 0.0.0.0 so phones on the same Wi-Fi can open it")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    host = "0.0.0.0" if args.lan else "127.0.0.1"
    srv = create_server(host, args.port)
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    print(f"OVS_DASHBOARD_RUNNING (read-only intake/preview/export/quotes): {url}")
    if args.lan:
        print("Mobile LAN access enabled on the same Wi-Fi.")
    print("Note: Video editing stays in Antigravity / CLI (`python ovs.py plan|blueprint|produce`). Ctrl+C to stop.")
    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
