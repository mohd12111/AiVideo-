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
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
STUDIO_DIR = Path(__file__).resolve().parent
UI_DIR = STUDIO_DIR / "ui"

sys.path.insert(0, str(SRC / "core"))
sys.path.insert(0, str(SRC / "agency"))
sys.path.insert(0, str(STUDIO_DIR))
from paths import CLIENTS_DIR, PRESETS_DIR, list_clients, resolve_project, safe_slug  # noqa: E402
from jobs import JobManager  # noqa: E402
from media_stream import resolve_safe_media, serve_media  # noqa: E402
from pipeline_runner import run_master_pipeline  # noqa: E402
import ai_router  # noqa: E402
import style_learner  # noqa: E402
import brand_kit  # noqa: E402
import scene_builder  # noqa: E402
import ai_usage  # noqa: E402
import toolchain_runner  # noqa: E402
import stock_media  # noqa: E402
import versioning  # noqa: E402
import agent_crew  # noqa: E402
import creative_presets  # noqa: E402

STUDIO_VERSION = "7.4.0"
INSTALL_STAMP = CLIENTS_DIR / ".ovs_installed.ok"
SCORES_FILE = CLIENTS_DIR / ".ovs_scores.json"
HISTORY_FILE = CLIENTS_DIR / ".ovs_history.json"
_NO_WIN = 0x08000000 if os.name == "nt" else 0


def _norm_rel(rel: str) -> str:
    return str(rel or "").replace("\\", "/").lstrip("/")


def _load_history() -> dict[str, list[dict[str, Any]]]:
    try:
        if HISTORY_FILE.exists():
            raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {_norm_rel(k): v for k, v in raw.items() if isinstance(v, list)}
    except Exception:
        pass
    return {}


def _save_history(hist: dict[str, list[dict[str, Any]]]) -> None:
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(hist, indent=2), encoding="utf-8")
    except Exception:
        pass


def _append_unique(hist: dict[str, list[dict[str, Any]]], rel: str, entry: dict[str, Any]) -> bool:
    key = _norm_rel(rel)
    if not key:
        return False
    items = list(hist.get(key) or [])
    sig = (entry.get("action", ""), entry.get("at", ""), entry.get("detail", ""))
    for ex in items:
        if (ex.get("action", ""), ex.get("at", ""), ex.get("detail", "")) == sig:
            return False
    items.append(entry)
    items.sort(key=lambda x: str(x.get("at") or ""))
    hist[key] = items[-100:]
    return True


def _backfill_history_from_disk() -> int:
    """Idempotently populate history from existing scores, edit .meta.json sidecars & scenes manifests."""
    added = 0
    with _META_LOCK:
        hist = _load_history()
        # 1. Backfill from .ovs_scores.json
        for rel, sc in (_load_scores() or {}).items():
            nrel = _norm_rel(rel)
            if not nrel or not sc:
                continue
            scored_at = str(sc.get("scored_at") or "").strip()
            at_ts = scored_at if len(scored_at) >= 16 else (scored_at + " 00:00" if scored_at else time.strftime("%Y-%m-%d %H:%M:%S"))
            if len(at_ts) == 16:
                at_ts += ":00"
            subs = sc.get("sub_scores") or {}
            detail = (
                f"Quality scored {int(sc.get('score_100') or 0)}/100 "
                f"(focus {round(float(subs.get('focus', 0)))}, "
                f"shake {round(float(subs.get('camera_shake', 0)))}, "
                f"lighting {round(float(subs.get('lighting', 0)))})"
            )
            # Avoid duplicate score entry for same score & minute
            already = any(
                e.get("action") == "score" and f"scored {int(sc.get('score_100') or 0)}/100" in str(e.get("detail") or "")
                for e in (hist.get(nrel) or [])
            )
            if not already:
                if _append_unique(hist, nrel, {"at": at_ts, "action": "score", "detail": detail, "meta": {"score_100": int(sc.get("score_100") or 0)}}):
                    added += 1

        # 2. Backfill from preview *.meta.json sidecars
        if CLIENTS_DIR.exists():
            for meta_file in sorted(CLIENTS_DIR.glob("*/02_auto_workspace/previews/*/*.meta.json")):
                try:
                    m = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                at_raw = str(m.get("created_at") or "").strip()
                at_ts = (at_raw + ":00") if len(at_raw) == 16 else (at_raw or time.strftime("%Y-%m-%d %H:%M:%S"))
                ver = int(m.get("version") or 1)
                act = "edit" if ver == 1 else "changes"
                prompt = str(m.get("prompt") or "").strip()
                lut = str(m.get("lut") or "auto")
                clarity = float(m.get("clarity") or 0.14)
                lufs = float(m.get("target_lufs") or -14.0)
                sc_cnt = int(m.get("scene_count") or 0)
                sc_txt = f", {sc_cnt} scenes" if sc_cnt > 1 else ""
                desc = (
                    f"Edit v{ver} — \"{prompt}\" "
                    f"(LUT: {lut}, clarity {clarity:.2f}, "
                    f"{'brand style ON' if m.get('applied_learned_style') else 'manual'}, "
                    f"{lufs:.0f} LUFS{sc_txt})"
                )
                prev_rel = _norm_rel(str(m.get("preview_rel") or ""))
                clean_rel = _norm_rel(str(m.get("clean_rel") or ""))
                src_rel = _norm_rel(str(m.get("source_rel") or ""))
                for tgt_rel, d_txt in (
                    (prev_rel, desc),
                    (clean_rel, f"Clean Edit v{ver} — \"{prompt}\" (LUT: {lut}, clarity {clarity:.2f}{sc_txt})"),
                    (src_rel, f"Produced {Path(prev_rel).name if prev_rel else f'v{ver}'}: \"{prompt}\""),
                ):
                    if not tgt_rel:
                        continue
                    already = any(
                        e.get("action") == act and f"v{ver}" in str(e.get("detail") or "") and prompt in str(e.get("detail") or "")
                        for e in (hist.get(tgt_rel) or [])
                    )
                    if not already and _append_unique(hist, tgt_rel, {"at": at_ts, "action": act, "detail": d_txt, "meta": {"version": ver}}):
                        added += 1

                # Propagate source score into preview history if source had a score
                if prev_rel and src_rel:
                    for e in list(hist.get(src_rel) or []):
                        if e.get("action") == "score":
                            already_sc = any(
                                x.get("action") == "score" and x.get("detail") == e.get("detail")
                                for x in (hist.get(prev_rel) or [])
                            )
                            if not already_sc and _append_unique(hist, prev_rel, dict(e)):
                                added += 1

            # 3. Backfill from scenes_manifest.json files
            for mf in sorted(CLIENTS_DIR.glob("*/02_auto_workspace/project_scenes/*/*/scenes_manifest.json")):
                try:
                    sm = json.loads(mf.read_text(encoding="utf-8"))
                except Exception:
                    continue
                cnt = int(sm.get("scene_count") or 0)
                if cnt <= 1:
                    continue
                at_raw = str(sm.get("created_at") or "").strip()
                at_ts = (at_raw + ":00") if len(at_raw) == 16 else (at_raw or time.strftime("%Y-%m-%d %H:%M:%S"))
                txs = ", ".join(sm.get("transitions_used") or []) or "hard cut"
                detail = f"Split into {cnt} scenes ({sm.get('method', 'beats')}, avg {sm.get('avg_sec', 0)}s, transitions: {txs})"
                for rel_k in ("clean_rel", "source_rel"):
                    tgt = _norm_rel(str(sm.get(rel_k) or ""))
                    if tgt and _append_unique(hist, tgt, {"at": at_ts, "action": "scenes", "detail": detail, "meta": {"scene_count": cnt}}):
                        added += 1

        if added > 0:
            _save_history(hist)
    return added


def _find_scenes_manifest(target: Path) -> Path | None:
    """Locate the latest scenes_manifest.json linked to a raw, clean cut, or preview video."""
    if not CLIENTS_DIR.exists():
        return None
    nrel = _norm_rel(target.relative_to(ROOT).as_posix()) if ROOT in target.resolve().parents else ""
    # 1. Direct sidecar link on preview files
    side = target.with_suffix(".meta.json")
    if side.exists():
        try:
            m = json.loads(side.read_text(encoding="utf-8"))
            cand_rel = str(m.get("scenes_manifest_rel") or "")
            if cand_rel:
                cand = (ROOT / cand_rel).resolve()
                if cand.exists() and CLIENTS_DIR.resolve() in cand.parents:
                    return cand
        except Exception:
            pass
    # 2. Match clean_rel or source_rel inside client's project_scenes folder
    try:
        client_slug = target.relative_to(CLIENTS_DIR).parts[0]
    except Exception:
        return None
    ps_root = CLIENTS_DIR / client_slug / "02_auto_workspace" / "project_scenes"
    if not ps_root.exists():
        return None
    best: Path | None = None
    best_mtime = 0.0
    for mf in ps_root.glob("*/*/scenes_manifest.json"):
        try:
            sm = json.loads(mf.read_text(encoding="utf-8"))
            if nrel and nrel in (_norm_rel(sm.get("clean_rel", "")), _norm_rel(sm.get("source_rel", ""))):
                mt = mf.stat().st_mtime
                if mt >= best_mtime:
                    best = mf
                    best_mtime = mt
        except Exception:
            continue
    return best


def _log_video_change(rel: str, action: str, detail: str, meta: dict[str, Any] | None = None, *, inherit_from: str = "") -> None:
    nrel = _norm_rel(rel)
    if not nrel:
        return
    inh = _norm_rel(inherit_from)
    with _META_LOCK:
        hist = _load_history()
        entries = list(hist.get(inh, [])) if inh and inh in hist else list(hist.get(nrel, []))
        entries.append({
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "detail": detail,
            "meta": meta or {},
        })
        hist[nrel] = entries[-100:]
        _save_history(hist)


def _move_history_key(old_rel: str, new_rel: str, action: str, detail: str) -> None:
    if not old_rel or not new_rel:
        return
    with _META_LOCK:
        hist = _load_history()
        entries = list(hist.pop(old_rel, []))
        entries.append({
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "detail": detail,
            "meta": {},
        })
        hist[new_rel] = entries[-80:]
        _save_history(hist)


def _load_scores() -> dict[str, dict[str, Any]]:
    try:
        if SCORES_FILE.exists():
            return json.loads(SCORES_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_scores(scores: dict[str, dict[str, Any]]) -> None:
    try:
        SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
        SCORES_FILE.write_text(json.dumps(scores, indent=2), encoding="utf-8")
    except Exception:
        pass


def _bucket_dir(proj: Any, bucket: str) -> Path:
    b = (bucket or "raw").lower()
    if b in ("logo", "logos"):
        return proj.client_dir / "assets" / "logos"
    if b in ("style_ref", "style_refs", "style"):
        return proj.client_dir / "assets" / "style_references"
    if b in ("broll", "image", "images", "attach", "attachments"):
        return proj.client_dir / "assets" / "broll"
    if b in ("music", "audio"):
        return proj.client_dir / "assets" / "audio" / "music"
    if b in ("brief", "briefs", "notes", "doc"):
        return proj.raw_dir
    if b in ("cuts", "cut", "merged"):
        return proj.merged_dir / proj.project
    if b in ("preview", "previews", "watermark"):
        return proj.previews_dir / proj.project
    if b in ("final", "edited", "deliveries"):
        return proj.deliveries_dir
    if b == "ads":
        return proj.deliveries_dir / "ads"
    if b == "thumbs":
        return proj.deliveries_dir / "thumbnails"
    if b == "client":
        return proj.client_dir
    return proj.raw_dir

LUTS_DIR = ROOT / "assets" / "luts"
BLUEPRINTS_DIR = PRESETS_DIR / "ad_blueprints"
ARCS_DIR = PRESETS_DIR / "story_arcs"
THUMB_CACHE = CLIENTS_DIR / ".ovs_thumbs"
PROXY_CACHE = CLIENTS_DIR / ".ovs_proxies"
META_CACHE_FILE = CLIENTS_DIR / ".ovs_meta_cache.json"
TRASH_DIR = CLIENTS_DIR / ".trash"
_META_LOCK = threading.Lock()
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
CLIENT_ONLY_ROOTS = [CLIENTS_DIR]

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


def _res_label(w: int, h: int) -> str:
    long_side = max(w, h)
    if long_side >= 3800:
        return "4K"
    if long_side >= 2500:
        return "2K"
    if long_side >= 1900:
        return "1080p"
    if long_side >= 1200:
        return "720p"
    if long_side > 0:
        return f"{min(w, h)}p"
    return ""


def _load_meta_cache() -> dict[str, dict[str, Any]]:
    try:
        if META_CACHE_FILE.exists():
            return json.loads(META_CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_meta_cache(cache: dict[str, dict[str, Any]]) -> None:
    try:
        META_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        META_CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
    except Exception:
        pass


def _probe_video_meta(target: Path, force: bool = False) -> dict[str, Any]:
    """Fast cached ffprobe metadata (resolution, FPS, duration, codec)."""
    if target.suffix.lower() not in VIDEO_EXTS or not target.exists():
        return {}
    st = target.stat()
    sig = f"{target.resolve()}|{st.st_mtime_ns}|{st.st_size}"
    with _META_LOCK:
        cache = _load_meta_cache()
        if not force and sig in cache:
            return cache[sig]
    info: dict[str, Any] = {}
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name,r_frame_rate:format=duration",
            "-of", "json", str(target),
        ], capture_output=True, text=True, timeout=8)
        if r.returncode == 0:
            data = json.loads(r.stdout or "{}")
            st0 = (data.get("streams") or [{}])[0]
            w = int(st0.get("width") or 0)
            h = int(st0.get("height") or 0)
            fps_raw = str(st0.get("r_frame_rate") or "0/1")
            fps = 0.0
            if "/" in fps_raw:
                num, den = fps_raw.split("/", 1)
                fps = round(float(num) / float(den), 2) if float(den or 0) else 0.0
            dur = round(float((data.get("format") or {}).get("duration") or 0.0), 1)
            info = {
                "width": w, "height": h,
                "res_label": _res_label(w, h),
                "fps": int(round(fps)) if abs(fps - round(fps)) < 0.08 else fps,
                "duration": dur,
                "codec": str(st0.get("codec_name") or ""),
            }
            with _META_LOCK:
                cache = _load_meta_cache()
                cache[sig] = info
                _save_meta_cache(cache)
    except Exception:
        return {}
    return info


def _make_browser_proxy(target: Path) -> Path | None:
    """Create or return a lightweight 720p H.264 stream proxy for smooth browser scrubbing."""
    if target.suffix.lower() not in VIDEO_EXTS or not target.exists():
        return None
    PROXY_CACHE.mkdir(parents=True, exist_ok=True)
    st = target.stat()
    sig = f"{target.resolve()}|{st.st_mtime_ns}|{st.st_size}"
    digest = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:16]
    proxy = PROXY_CACHE / f"{digest}_720p.mp4"
    if proxy.exists() and proxy.stat().st_size > 1000:
        return proxy
    tmp = proxy.with_suffix(".tmp.mp4")
    r = subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(target),
        "-vf", "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(tmp),
    ], capture_output=True, timeout=180)
    if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1000:
        tmp.replace(proxy)
        return proxy
    tmp.unlink(missing_ok=True)
    return None


def _file_entry(f: Path, bucket: str) -> dict[str, Any]:
    ext = f.suffix.lower()
    kind = "video" if ext in VIDEO_EXTS else ("image" if ext in IMAGE_EXTS else "other")
    entry: dict[str, Any] = {
        "name": f.name,
        "size": f.stat().st_size,
        "mtime": int(f.stat().st_mtime),
        "rel": f.relative_to(ROOT).as_posix(),
        "kind": kind,
        "bucket": bucket,
    }
    if kind == "video":
        meta = _probe_video_meta(f)
        if meta:
            entry["meta"] = meta
        sc = _load_scores().get(entry["rel"])
        if sc:
            entry["score"] = sc
        h_list = _load_history().get(entry["rel"]) or []
        entry["history_count"] = len(h_list)
        if h_list:
            entry["last_change"] = h_list[-1]
        mf = _find_scenes_manifest(f)
        if mf is not None:
            try:
                sm = json.loads(mf.read_text(encoding="utf-8"))
                entry["scenes_count"] = int(sm.get("scene_count") or 0)
            except Exception:
                pass
    return entry


def list_meta() -> dict[str, Any]:
    CLIENTS_DIR.mkdir(parents=True, exist_ok=True)
    clients = list_clients()
    client_cards: list[dict[str, Any]] = []
    projects_map: dict[str, list[dict[str, Any]]] = {}

    for c in clients:
        cdir = CLIENTS_DIR / c
        # Load brand.json cleanly (supports both brand_kit v1 & legacy keys)
        brand = {
            "name": c.replace("_", " ").title(),
            "accent": "#2563eb",
            "secondary": "#0c0f14",
            "preset": "general_clean",
            "cta": "CONTACT US",
            "logo_rel": "",
            "business_profile": {},
            "business_summary": "",
        }
        bj = cdir / "brand.json"
        if bj.exists():
            try:
                bd = json.loads(bj.read_text(encoding="utf-8"))
                brand["name"] = bd.get("business_name") or bd.get("name") or brand["name"]
                brand["accent"] = bd.get("brand_color") or bd.get("accent_color") or bd.get("accent") or brand["accent"]
                brand["secondary"] = bd.get("secondary_color") or brand["secondary"]
                brand["preset"] = bd.get("default_preset") or bd.get("preset") or brand["preset"]
                brand["cta"] = bd.get("default_cta") or bd.get("cta") or brand["cta"]
                brand["business_profile"] = bd.get("business_profile") or {}
                brand["business_summary"] = brand_kit.format_business_summary(bd)
            except Exception:
                pass
        lg_dir = cdir / "assets" / "logos"
        if lg_dir.exists():
            logos = sorted(p for p in lg_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
            if logos:
                brand["logo_rel"] = logos[0].relative_to(ROOT).as_posix()

        # Union episode names from raw, cuts, previews & final exports
        up_root = cdir / "01_raw_uploads"
        cuts_root = cdir / "02_auto_workspace" / "merged_rough_cuts"
        prev_root = cdir / "02_auto_workspace" / "previews"
        deliv_root = cdir / "03_final_deliveries"
        ep_names: set[str] = set()
        for rdir in (up_root, deliv_root):
            if rdir.exists():
                ep_names |= {d.name for d in rdir.iterdir() if d.is_dir() and not d.name.startswith(".")}

        projs: list[dict[str, Any]] = []
        raw_total = edited_total = 0
        cover_rel = ""

        for ep in sorted(ep_names):
            raw_dir = up_root / ep
            cuts_dir = cuts_root / ep
            prev_dir = prev_root / ep
            deliv_dir = deliv_root / ep
            qa_dir = cdir / "02_auto_workspace" / "analysis_and_scripts" / ep

            raw_files = [_file_entry(f, "raw") for f in sorted(raw_dir.iterdir()) if f.is_file() and f.suffix.lower() in ALLOWED_EXTS] if raw_dir.exists() else []
            cut_files: list[dict[str, Any]] = []
            if cuts_dir.exists():
                for f in sorted(cuts_dir.iterdir()):
                    if f.is_file() and f.suffix.lower() in ALLOWED_EXTS:
                        cut_files.append(_file_entry(f, "cuts"))
            if cuts_root.exists():
                for f in sorted(cuts_root.iterdir()):
                    if f.is_file() and f.suffix.lower() in VIDEO_EXTS and f.stem.lower().startswith(ep.lower()):
                        cut_files.append(_file_entry(f, "cuts"))

            preview_files: list[dict[str, Any]] = []
            if prev_dir.exists():
                for f in sorted(prev_dir.iterdir()):
                    if f.is_file() and f.suffix.lower() in VIDEO_EXTS:
                        ent = _file_entry(f, "preview")
                        side = f.with_suffix(".meta.json")
                        if side.exists():
                            try:
                                ent["edit_meta"] = json.loads(side.read_text(encoding="utf-8"))
                            except Exception:
                                pass
                        preview_files.append(ent)
            if prev_root.exists():
                for f in sorted(prev_root.iterdir()):
                    if f.is_file() and f.suffix.lower() in VIDEO_EXTS and f.stem.lower().startswith(ep.lower()):
                        preview_files.append(_file_entry(f, "preview"))

            edited_files: list[dict[str, Any]] = []
            thumbs: list[dict[str, Any]] = []
            if deliv_dir.exists():
                for f in sorted(deliv_dir.rglob("*")):
                    if not f.is_file():
                        continue
                    ext = f.suffix.lower()
                    entry = _file_entry(f, "final")
                    entry["name"] = f.relative_to(deliv_dir).as_posix()
                    if ext in VIDEO_EXTS or ext in {".zip", ".md", ".txt"}:
                        edited_files.append(entry)
                    elif ext in IMAGE_EXTS:
                        thumbs.append(entry)

            # Tag canonical v1/v2/v3 version numbers & is_latest flags across all stage folders
            versioning.tag_latest_flags(cut_files)
            versioning.tag_latest_flags(preview_files)
            versioning.tag_latest_flags(edited_files)

            proofs = []
            if qa_dir.exists():
                for f in sorted(qa_dir.rglob("*.png")):
                    proofs.append({"name": f.name, "rel": f.relative_to(ROOT).as_posix()})

            # Pick best episode poster (chosen episode_cover.jpg -> final export -> preview -> cut -> raw video -> thumb)
            ep_poster = ""
            cover_cand = deliv_dir / "thumbnails" / "episode_cover.jpg"
            if cover_cand.exists():
                ep_poster = cover_cand.relative_to(ROOT).as_posix()
            if not ep_poster:
                for cand_list, filt in (
                    (thumbs, lambda x: "THUMBNAIL_16x9" in x["name"] or "THUMB_01" in x["name"]),
                    (edited_files, lambda x: x["kind"] == "video"),
                    (preview_files, lambda x: x["kind"] == "video"),
                    (cut_files, lambda x: x["kind"] == "video"),
                    (raw_files, lambda x: x["kind"] == "video"),
                    (raw_files, lambda x: x["kind"] == "image"),
                    (thumbs, lambda x: True),
                ):
                    hit = next((x for x in cand_list if filt(x)), None)
                    if hit:
                        ep_poster = hit["rel"]
                        break
            if not cover_rel and ep_poster:
                cover_rel = ep_poster

            raw_v_cnt = sum(1 for x in raw_files if x["kind"] == "video")
            cut_v_cnt = sum(1 for x in cut_files if x["kind"] == "video")
            prev_v_cnt = sum(1 for x in preview_files if x["kind"] == "video")
            ed_v_cnt = sum(1 for x in edited_files if x["kind"] == "video")
            raw_total += raw_v_cnt
            edited_total += ed_v_cnt

            projs.append({
                "name": ep,
                "client": c,
                "poster_rel": ep_poster,
                "raw_videos": raw_v_cnt,
                "cut_videos": cut_v_cnt,
                "preview_videos": prev_v_cnt,
                "edited_videos": ed_v_cnt,
                "ad_videos": sum(1 for x in edited_files if x["kind"] == "video" and "/ads/" in x["rel"].lower()),
                "thumb_count": len(thumbs),
                "files": raw_files,
                "cuts": cut_files,
                "previews": preview_files,
                "outputs": edited_files,
                "thumbs": thumbs,
                "proofs": proofs,
            })

        projects_map[c] = projs
        ls = style_learner.load_learned_style(c)
        ls_refs = style_learner.list_style_refs(c)
        ls_prefs = ls.get("preferences") or {}
        client_cards.append({
            "slug": c,
            "name": brand["name"],
            "accent": brand["accent"],
            "secondary": brand["secondary"],
            "preset": brand["preset"],
            "cta": brand["cta"],
            "logo_rel": brand["logo_rel"],
            "cover_rel": cover_rel,
            "business_profile": brand["business_profile"],
            "business_summary": brand["business_summary"],
            "has_profile": bool(any(str(v).strip() for k, v in (brand["business_profile"] or {}).items() if k != "tone") or (brand["business_profile"] or {}).get("tone")),
            "episode_count": len(projs),
            "raw_video_count": raw_total,
            "edited_video_count": edited_total,
            "learned_style": {
                "has_style": bool(ls_prefs),
                "lut": ls_prefs.get("lut", ""),
                "pacing": ls_prefs.get("pacing", ""),
                "transition_style": ls_prefs.get("transition_style", ""),
                "caption_style": ls_prefs.get("caption_style", ""),
                "camera_style": ls_prefs.get("camera_style", ""),
                "color_mood": ls_prefs.get("color_mood", ""),
                "visual_notes": ls_prefs.get("visual_notes", ""),
                "vision_used": bool(ls_prefs.get("vision_used")),
                "target_lufs": ls_prefs.get("target_lufs"),
                "clarity": ls_prefs.get("clarity"),
                "bpm": ls_prefs.get("bpm"),
                "auto_summary": ls_prefs.get("auto_summary", ""),
                "custom_notes": ls.get("custom_notes", ""),
                "ref_count": len(ls_refs),
                "updated_at": ls.get("updated_at", ""),
            },
        })

    # Compute real dashboard totals & video score leaderboard
    scores_map = _load_scores()
    d_raw = d_cuts = d_prev = d_final = d_bytes = 0
    for c_projs in projects_map.values():
        for ep in c_projs:
            for k, arr in (("raw", ep.get("files", [])), ("cuts", ep.get("cuts", [])), ("prev", ep.get("previews", [])), ("final", ep.get("outputs", []))):
                v_cnt = sum(1 for x in arr if x.get("kind") == "video")
                if k == "raw":
                    d_raw += v_cnt
                elif k == "cuts":
                    d_cuts += v_cnt
                elif k == "prev":
                    d_prev += v_cnt
                else:
                    d_final += v_cnt
                d_bytes += sum(int(x.get("size") or 0) for x in arr)
    score_rows = []
    for rel, sc in scores_map.items():
        if (ROOT / rel).exists():
            score_rows.append({"rel": rel, "name": Path(rel).name, **sc})
    score_rows.sort(key=lambda x: -float(x.get("score_100") or 0))
    avg_score = round(sum(float(x.get("score_100") or 0) for x in score_rows) / len(score_rows), 1) if score_rows else 0.0
    dashboard = {
        "total_clients": len(client_cards),
        "total_episodes": sum(c["episode_count"] for c in client_cards),
        "raw_videos": d_raw,
        "cut_videos": d_cuts,
        "preview_videos": d_prev,
        "final_videos": d_final,
        "total_gb": round(d_bytes / (1024 ** 3), 2),
        "clients_with_style": sum(1 for c in client_cards if c.get("learned_style", {}).get("has_style")),
        "scored_count": len(score_rows),
        "avg_score": avg_score,
        "scores": score_rows[:20],
    }

    luts = sorted(p.name for p in LUTS_DIR.glob("*.cube")) if LUTS_DIR.exists() else []
    music = sorted(f.relative_to(ROOT).as_posix() for f in (ROOT / "assets" / "audio" / "music").glob("*") if f.is_file()) if (ROOT / "assets" / "audio" / "music").exists() else []
    return {
        "version": STUDIO_VERSION,
        "dashboard": dashboard,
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
        elif path == "/api/video/history":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing file."}, 403)
                return
            norm_rel = _norm_rel(target.relative_to(ROOT).as_posix())
            _backfill_history_from_disk()
            items = list(reversed(_load_history().get(norm_rel) or []))
            self._send_json({"ok": True, "rel": norm_rel, "name": target.name, "count": len(items), "items": items})
        elif path == "/api/video/scenes":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing file."}, 403)
                return
            agent_rep = None
            side = target.with_suffix(".meta.json")
            if side.exists():
                try:
                    agent_rep = (json.loads(side.read_text(encoding="utf-8")).get("agent_report") or None)
                except Exception:
                    pass
            mf = _find_scenes_manifest(target)
            if mf is None or not mf.exists():
                self._send_json({"ok": True, "scene_count": 0, "scenes": [], "manifest": None, "agent_report": agent_rep})
                return
            try:
                sm = json.loads(mf.read_text(encoding="utf-8"))
                self._send_json({"ok": True, "scene_count": int(sm.get("scene_count") or 0), "scenes": sm.get("scenes") or [], "manifest": sm, "agent_report": agent_rep})
            except Exception as exc:
                self._send_json({"error": f"Failed to read scenes manifest: {exc}"}, 500)
        elif path == "/api/creative/presets":
            self._send_json(creative_presets.get_public_presets())
        elif path == "/api/video/diff":
            qs = urllib.parse.parse_qs(parsed.query)
            rel_a = (qs.get("a") or [""])[0]
            rel_b = (qs.get("b") or [""])[0]
            scores_map = _load_scores()

            def _snap(r: str) -> dict[str, Any]:
                tp = resolve_safe_media(r, CLIENT_ONLY_ROOTS)
                if tp is None:
                    return {}
                em: dict[str, Any] = {}
                sd = tp.with_suffix(".meta.json")
                if sd.exists():
                    try:
                        em = json.loads(sd.read_text(encoding="utf-8"))
                    except Exception:
                        pass
                ca = em.get("creative_applied") or {}
                ar = em.get("agent_report") or {}
                nr = _norm_rel(tp.relative_to(ROOT).as_posix())
                sc = scores_map.get(nr) or {}
                return {
                    "name": tp.name,
                    "rel": nr,
                    "version": em.get("version") or versioning.extract_version(tp.name),
                    "prompt": em.get("prompt") or "",
                    "lut": em.get("lut") or ca.get("lut") or "",
                    "music": ca.get("music_track") or "",
                    "scenes": em.get("scene_count") or 0,
                    "transitions": ", ".join(em.get("transitions_used") or []),
                    "captions_style": ca.get("captions_style") or em.get("caption_style") or "",
                    "captions_placement": ca.get("captions_placement") or em.get("caption_placement") or "",
                    "camera_style": ca.get("camera_style") or em.get("camera_style") or "",
                    "agent_passes": ar.get("passes_run") or 0,
                    "vision_score": ar.get("vision_score"),
                    "lufs": ar.get("lufs"),
                    "score_100": sc.get("score_100"),
                }

            self._send_json({"ok": True, "a": _snap(rel_a), "b": _snap(rel_b)})
        elif path == "/api/client/profile":
            qs = urllib.parse.parse_qs(parsed.query)
            cli = safe_slug((qs.get("client") or ["default_client"])[0])
            bp = CLIENTS_DIR / cli / "brand.json"
            kit = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
            self._send_json({
                "ok": True,
                "client": cli,
                "profile": kit,
                "summary": brand_kit.format_business_summary(kit),
            })
        elif path == "/api/style/status":
            qs = urllib.parse.parse_qs(parsed.query)
            cli = safe_slug((qs.get("client") or ["default_client"])[0])
            self._send_json({
                "ok": True,
                "client": cli,
                "refs": style_learner.list_style_refs(cli),
                "style": style_learner.load_learned_style(cli),
            })
        elif path == "/api/thumbnails/list":
            qs = urllib.parse.parse_qs(parsed.query)
            cli = safe_slug((qs.get("client") or ["default_client"])[0])
            ep = safe_slug((qs.get("folder") or ["episode_01"])[0], "episode_01")
            proj = resolve_project(ep, client=cli, must_exist=False)
            tdir = proj.deliveries_dir / "thumbnails"
            items = []
            cover_rel = ""
            if tdir.exists():
                for f in sorted(tdir.iterdir()):
                    if f.is_file() and f.suffix.lower() in IMAGE_EXTS:
                        rel = f.relative_to(ROOT).as_posix()
                        if f.name == "episode_cover.jpg":
                            cover_rel = rel
                        items.append({"name": f.name, "rel": rel, "size": f.stat().st_size, "is_cover": f.name == "episode_cover.jpg"})
            self._send_json({"ok": True, "client": cli, "folder": ep, "cover_rel": cover_rel, "items": items})
        elif path == "/api/ai/config":
            self._send_json(ai_router.get_public_config())
        elif path == "/api/ai/usage":
            self._send_json(ai_usage.get_summary())
        elif path == "/api/toolchain/status":
            self._send_json(toolchain_runner.probe_toolchain())
        elif path == "/api/stock/config":
            self._send_json(stock_media.get_public_config())
        elif path == "/api/system/status":
            hf_exe = shutil.which("hyperframes") or shutil.which("hyperframes.cmd")
            def _ver(cmd: list[str]) -> str:
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=5, creationflags=_NO_WIN)
                    ln = ((r.stdout or r.stderr).strip().splitlines() or ["ok"])[0]
                    return ln[:64]
                except Exception:
                    return "not found"
            latest_tag = "offline"
            update_available = False
            try:
                req = urllib.request.Request(
                    "https://api.github.com/repos/mohd12111/AiVideo-/tags",
                    headers={"User-Agent": f"open-video-studio/{STUDIO_VERSION}"},
                )
                with urllib.request.urlopen(req, timeout=4) as resp:
                    tags = json.loads(resp.read().decode("utf-8"))
                if tags:
                    latest_tag = str(tags[0].get("name") or "").strip()
                    cur_v = tuple(int(x) for x in STUDIO_VERSION.split(".") if x.isdigit())
                    lat_v = tuple(int(x) for x in latest_tag.lstrip("v").split(".") if x.isdigit())
                    update_available = bool(lat_v and lat_v > cur_v)
            except Exception:
                pass
            updates_state_file = CLIENTS_DIR / ".ovs_updates_state.json"
            upd_state: dict[str, Any] = {}
            if updates_state_file.exists():
                try:
                    upd_state = json.loads(updates_state_file.read_text(encoding="utf-8"))
                except Exception:
                    upd_state = {}
            deps_now = _probe_deps()
            models_now = {
                "yunet": (ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx").exists(),
                "rnnoise": (ROOT / "assets" / "models" / "sh.rnnn").exists(),
            }
            all_up_to_date = (
                not update_available
                and all(deps_now.values())
                and all(models_now.values())
                and (upd_state.get("all_ok") is True or latest_tag in (f"v{STUDIO_VERSION}", "offline"))
            )
            self._send_json({
                "current_version": STUDIO_VERSION,
                "latest_tag": latest_tag,
                "update_available": update_available,
                "all_up_to_date": all_up_to_date,
                "last_updated_at": upd_state.get("last_updated_at", ""),
                "is_git_repo": (ROOT / ".git").exists(),
                "tools": {
                    "ffmpeg": _ver(["ffmpeg", "-version"]) if shutil.which("ffmpeg") else "not found",
                    "node": _ver(["node", "--version"]) if shutil.which("node") else "not found",
                    "hyperframes": _ver([hf_exe, "--version"]) if hf_exe else "not found",
                    "yt_dlp": _ver(["yt-dlp", "--version"]) if shutil.which("yt-dlp") else "not found",
                    "auto_editor": _ver(["auto-editor", "--version"]) if shutil.which("auto-editor") else "not found",
                },
                "deps": deps_now,
                "models": models_now,
                "ai": ai_router.get_public_config(),
            })
        elif path == "/api/probe":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, ALLOWED_MEDIA_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing media file."}, 403)
                return
            self._send_json({"ok": True, "rel": rel, "meta": _probe_video_meta(target, force=True)})
        elif path == "/api/proxy":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing media file."}, 403)
                return
            proxy = _make_browser_proxy(target)
            serve_media(self, proxy if proxy else target)
        elif path == "/api/media":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            dl = (qs.get("download") or ["0"])[0] == "1"
            target = resolve_safe_media(rel, ALLOWED_MEDIA_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing media file."}, 403)
                return
            serve_media(self, target, download=dl)
        else:
            self._send_json({"error": "not found"}, 404)

    def _handle_upload(self, parsed: urllib.parse.ParseResult) -> None:
        qs = urllib.parse.parse_qs(parsed.query)
        client = safe_slug((qs.get("client") or ["default_client"])[0])
        folder = safe_slug((qs.get("folder") or ["episode_01"])[0], "episode_01")
        bucket = str((qs.get("bucket") or ["raw"])[0]).lower()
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
        dest_dir = _bucket_dir(proj, bucket)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = (dest_dir / fname).resolve()
        if dest_dir.resolve() not in dest.parents:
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
        rel_up = dest.relative_to(ROOT).as_posix()
        sz_mb = round(written / (1024 * 1024), 1)
        _log_video_change(rel_up, "upload", f"Uploaded to {bucket.upper()} folder ({sz_mb} MB)")
        self._send_json({"ok": True, "client": proj.client, "folder": proj.project, "file": fname, "bytes": written, "rel": rel_up})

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

        if parsed.path == "/api/jobs/clear":
            removed = JM.clear_finished()
            self._send_json({"ok": True, "removed": removed})
            return

        if parsed.path == "/api/client/init":
            kit = brand_kit.save_client_profile(client, data)
            self._send_json({"ok": True, "client": kit["slug"], "profile": kit, "summary": brand_kit.format_business_summary(kit)})
            return

        if parsed.path == "/api/client/profile":
            kit = brand_kit.save_client_profile(client, data)
            self._send_json({"ok": True, "client": kit["slug"], "profile": kit, "summary": brand_kit.format_business_summary(kit)})
            return

        if parsed.path == "/api/client/delete":
            raw_slug = str(data.get("client") or "").strip()
            slug = safe_slug(raw_slug, "")
            if not slug or slug in (".", ".."):
                self._send_json({"error": "Invalid client slug."}, 400)
                return
            cdir = (CLIENTS_DIR / slug).resolve()
            if CLIENTS_DIR.resolve() not in cdir.parents or not cdir.exists() or not cdir.is_dir():
                self._send_json({"error": f"Client '{slug}' not found."}, 404)
                return
            stamp = time.strftime("%Y%m%d_%H%M%S")
            trash_dest = TRASH_DIR / f"{stamp}_client_{slug}"
            trash_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(cdir), str(trash_dest))
            # Drop cached scores belonging to the trashed client
            with _META_LOCK:
                scores = _load_scores()
                prefix = f"clients/{slug}/"
                scores = {k: v for k, v in scores.items() if not k.startswith(prefix)}
                _save_scores(scores)
            self._send_json({"ok": True, "deleted": slug, "trash_name": trash_dest.name})
            return

        if parsed.path == "/api/video/history/note":
            rel = str(data.get("path") or "")
            note = str(data.get("note") or "").strip()
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or not note:
                self._send_json({"error": "Invalid file or empty note."}, 400)
                return
            norm_rel = target.relative_to(ROOT).as_posix()
            _log_video_change(norm_rel, "note", note)
            self._send_json({"ok": True, "rel": norm_rel, "items": list(reversed(_load_history().get(norm_rel) or []))})
            return

        if parsed.path == "/api/video/score":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid video file to score."}, 403)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            safe_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", target.stem)[:32] or "video"
            rel_hash = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:8]
            score_dir_name = f"{safe_stem}_{rel_hash}"
            out_dir = proj.analysis_dir / "cine_scores" / score_dir_name
            out_dir.mkdir(parents=True, exist_ok=True)
            skey = f"{client}/score_{score_dir_name}"
            if JM.has_active(skey):
                self._send_json({"error": "Already scoring this video."}, 409)
                return

            def _run_score(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, [
                    py, str(SRC / "core" / "cinematography_qa.py"),
                    "--video", str(target), "--out-dir", str(out_dir),
                ], stage=f"Scoring {target.name} (9 dimensions)")
                score_json = out_dir / "cine_score.json"
                if ok and score_json.exists():
                    res = json.loads(score_json.read_text(encoding="utf-8"))
                    ov_p = Path(str(res.get("overlay_png") or ""))
                    ov_rel = ov_p.relative_to(ROOT).as_posix() if ov_p.exists() and ROOT in ov_p.resolve().parents else ""
                    entry = {
                        "score_100": int(res.get("score_100") or 0),
                        "sub_scores": res.get("sub_scores") or {},
                        "improvements": res.get("improvements") or [],
                        "overlay_rel": ov_rel,
                        "client": client,
                        "folder": folder,
                        "scored_at": time.strftime("%Y-%m-%d %H:%M"),
                    }
                    with _META_LOCK:
                        scores = _load_scores()
                        scores[rel] = entry
                        _save_scores(scores)
                    _log_video_change(
                        rel, "score",
                        f"Quality scored {entry['score_100']}/100 (focus {round(float(entry['sub_scores'].get('focus', 0)))}, "
                        f"shake {round(float(entry['sub_scores'].get('camera_shake', 0)))}, "
                        f"lighting {round(float(entry['sub_scores'].get('lighting', 0)))})",
                    )
                    JM.update(jid_, status="done", progress=100,
                              stage=f"Scored {entry['score_100']} / 100!",
                              result={"score": entry, "rel": rel})
                else:
                    JM.update(jid_, status="error", progress=0, stage="Scoring failed", result={"tail": tail})

            jid = JM.enqueue(skey, f"Score Video ({target.name})", client, folder, _run_score)
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/client/logo-colors":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in IMAGE_EXTS:
                # Try first logo in client's assets/logos/
                lg_dir = CLIENTS_DIR / client / "assets" / "logos"
                logos = sorted(p for p in lg_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS) if lg_dir.exists() else []
                target = logos[0] if logos else None
            if target is None:
                self._send_json({"error": "Upload a logo image first."}, 400)
                return
            try:
                from PIL import Image
                img = Image.open(target).convert("RGBA")
                img.thumbnail((160, 160))
                # Drop transparent & pure white/black background pixels
                px = [
                    (r, g, b) for r, g, b, a in img.getdata()
                    if a > 180 and not (r > 242 and g > 242 and b > 242) and not (r < 14 and g < 14 and b < 14)
                ]
                if not px:
                    self._send_json({"ok": True, "colors": ["#2563eb", "#0f172a"]})
                    return
                tmp = Image.new("RGB", (len(px), 1))
                tmp.putdata(px)
                q = tmp.quantize(colors=6)
                pal = q.getpalette()[:18]
                counts = sorted(q.getcolors() or [], reverse=True)
                hexes = []
                for _, idx in counts:
                    r, g, b = pal[idx * 3 : idx * 3 + 3]
                    hx = f"#{r:02x}{g:02x}{b:02x}"
                    if hx not in hexes:
                        hexes.append(hx)
                self._send_json({"ok": True, "colors": hexes[:5] or ["#2563eb", "#0f172a"]})
            except Exception as exc:
                self._send_json({"error": f"Color extraction failed: {exc}"}, 500)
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

        if parsed.path == "/api/file/save-text":
            rel = str(data.get("path") or "")
            content = str(data.get("content") if data.get("content") is not None else "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in {".json", ".txt", ".md", ".csv", ".srt", ".ass", ".edl"}:
                self._send_json({"error": "Forbidden or non-text file."}, 403)
                return
            if target.suffix.lower() == ".json":
                try:
                    parsed_obj = json.loads(content)
                    content = json.dumps(parsed_obj, indent=2) + "\n"
                except Exception as exc:
                    self._send_json({"error": f"Invalid JSON: {exc}"}, 400)
                    return
            target.write_text(content, encoding="utf-8")
            self._send_json({"ok": True, "size": target.stat().st_size, "content": content})
            return

        if parsed.path == "/api/file/rename":
            rel = str(data.get("path") or "")
            new_raw = str(data.get("new_name") or "").strip()
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing file."}, 403)
                return
            if not new_raw:
                self._send_json({"error": "Enter a new filename."}, 400)
                return
            new_name = safe_filename(new_raw)
            if Path(new_name).suffix.lower() != target.suffix.lower():
                new_name = f"{Path(new_name).stem}{target.suffix}"
            dest = (target.parent / new_name).resolve()
            if target.parent.resolve() not in dest.parents:
                self._send_json({"error": "Invalid target filename."}, 400)
                return
            if dest.exists():
                self._send_json({"error": f"'{new_name}' already exists in this folder."}, 409)
                return
            target.rename(dest)
            new_rel = dest.relative_to(ROOT).as_posix()
            _move_history_key(target.relative_to(ROOT).as_posix(), new_rel, "rename", f"Renamed {target.name} -> {dest.name}")
            self._send_json({"ok": True, "old_rel": rel, "new_rel": new_rel, "name": dest.name})
            return

        if parsed.path == "/api/final/reopen":
            rel = str(data.get("path") or "")
            dest_stage = str(data.get("stage") or "cuts").lower()
            if dest_stage not in ("cuts", "preview"):
                dest_stage = "cuts"
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid final video file."}, 403)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            dest_dir = _bucket_dir(proj, dest_stage)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / target.name
            if dest.exists():
                stem = target.stem
                dest = dest_dir / f"{stem}_reopened_{time.strftime('%H%M%S')}{target.suffix}"
            shutil.move(str(target), str(dest))
            new_rel = dest.relative_to(ROOT).as_posix()
            # Carry over cached video score to the new location
            with _META_LOCK:
                scores = _load_scores()
                if rel in scores:
                    scores[new_rel] = scores.pop(rel)
                    _save_scores(scores)
            _move_history_key(rel, new_rel, "reopen", f"Reopened from Final Export -> {'Preview (Watermark)' if dest_stage == 'preview' else 'Cuts'}")
            self._send_json({"ok": True, "new_rel": new_rel, "stage": dest_stage, "name": dest.name})
            return

        if parsed.path == "/api/file/move":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing file."}, 403)
                return
            d_cli = safe_slug(str(data.get("dest_client") or client))
            d_ep = safe_slug(str(data.get("dest_episode") or folder), "episode_01")
            d_bucket = str(data.get("dest_bucket") or "raw").lower()
            d_proj = resolve_project(d_ep, client=d_cli, must_exist=False).ensure()
            dest_dir = _bucket_dir(d_proj, d_bucket)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = (dest_dir / target.name).resolve()
            if dest_dir.resolve() not in dest.parents:
                self._send_json({"error": "Invalid move destination."}, 400)
                return
            if dest.exists():
                self._send_json({"error": f"'{target.name}' already exists in {d_cli}/{d_ep}/{d_bucket}."}, 409)
                return
            shutil.move(str(target), str(dest))
            new_rel = dest.relative_to(ROOT).as_posix()
            _move_history_key(target.relative_to(ROOT).as_posix(), new_rel, "move", f"Moved to {d_cli}/{d_ep}/{d_bucket}")
            self._send_json({"ok": True, "new_rel": new_rel, "dest": f"{d_cli}/{d_ep}/{d_bucket}"})
            return

        if parsed.path == "/api/file/delete":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Forbidden or missing file."}, 403)
                return
            sub = target.relative_to(CLIENTS_DIR)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            trash_dest = TRASH_DIR / f"{stamp}_{sub.as_posix().replace('/', '__')}"
            trash_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target), str(trash_dest))
            self._send_json({"ok": True, "trashed": True, "trash_name": trash_dest.name})
            return

        if parsed.path == "/api/snapshot":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Forbidden or invalid video file."}, 403)
                return
            t_sec = max(0.0, float(data.get("time_sec") or 0.0))
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            out_dir = proj.deliveries_dir / "thumbnails"
            out_dir.mkdir(parents=True, exist_ok=True)
            safe_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", target.stem)[:48]
            out_jpg = out_dir / f"{safe_stem}_snap_{int(round(t_sec * 10)):04d}.jpg"
            r = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{t_sec:.2f}", "-i", str(target), "-frames:v", "1", "-q:v", "2", str(out_jpg),
            ], capture_output=True, text=True, timeout=15)
            if r.returncode != 0 or not out_jpg.exists():
                self._send_json({"error": f"Snapshot failed: {r.stderr.strip()[:200]}"}, 500)
                return
            _log_video_change(target.relative_to(ROOT).as_posix(), "snapshot", f"Saved frame snapshot at {t_sec:.1f}s -> {out_jpg.name}")
            self._send_json({"ok": True, "rel": out_jpg.relative_to(ROOT).as_posix(), "name": out_jpg.name})
            return

        if parsed.path == "/api/merge":
            files_in = data.get("files") or []
            if not isinstance(files_in, list) or len(files_in) < 2:
                self._send_json({"error": "Select at least 2 raw clips to merge."}, 400)
                return
            resolved_clips: list[Path] = []
            for rf in files_in:
                tp = resolve_safe_media(str(rf), CLIENT_ONLY_ROOTS)
                if tp is None or tp.suffix.lower() not in VIDEO_EXTS:
                    self._send_json({"error": f"Invalid clip: {rf}"}, 403)
                    return
                resolved_clips.append(tp)
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            cuts_dir = proj.merged_dir / proj.project
            cuts_dir.mkdir(parents=True, exist_ok=True)
            list_file = cuts_dir / f"{proj.project}_concat.txt"
            merge_ver = versioning.next_version(proj.project, [cuts_dir])
            out_cut = versioning.format_versioned_path(cuts_dir, proj.project, merge_ver, "MERGED", ".mp4")
            lines = [f"file '{str(c.resolve()).replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'" for c in resolved_clips]
            list_file.write_text("\n".join(lines), encoding="utf-8")

            def _run_merge(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, [
                    "ffmpeg", "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", str(list_file),
                    "-c", "copy", "-movflags", "+faststart", str(out_cut),
                ], stage=f"Merging {len(resolved_clips)} clips into Cuts (lossless)")
                if not ok:
                    ok, tail = JM.run_cmd(jid_, [
                        "ffmpeg", "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", str(list_file),
                        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out_cut),
                    ], stage="Merging clips into Cuts (high-clarity fallback)")
                if ok and out_cut.exists():
                    _log_video_change(
                        out_cut.relative_to(ROOT).as_posix(), "merge",
                        f"Merged {len(resolved_clips)} raw clips: {', '.join(c.name for c in resolved_clips[:5])}",
                    )
                JM.update(jid_, status="done" if ok else "error",
                          stage="Saved to Cuts folder!" if ok else "Merge failed",
                          progress=100 if ok else 0, result={"tail": tail, "out": out_cut.name})

            jid = JM.enqueue(jkey, f"Merge {len(resolved_clips)} clips -> Cuts ({folder})", client, folder, _run_merge)
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/watermark-preview":
            rel = str(data.get("path") or "")
            wm_text = str(data.get("text") or "DRAFT - APPROVAL COPY").strip() or "DRAFT - APPROVAL COPY"
            if not rel:
                self._send_json({"error": "Select a video first."}, 400)
                return
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid video file."}, 403)
                return
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            prev_dir = proj.previews_dir / proj.project
            prev_dir.mkdir(parents=True, exist_ok=True)
            safe_stem = versioning.clean_base_stem(target.name)
            wm_ver = versioning.next_version(safe_stem, [prev_dir])
            out_wm = versioning.format_versioned_path(prev_dir, safe_stem, wm_ver, "PREVIEW_WM", ".mp4")
            cmd = [py, str(SRC / "agency" / "review_draft.py"), "--input", str(target), "--out", str(out_wm), "--text", wm_text]

            def _run_wm(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, cmd, stage="Creating watermarked approval preview")
                if ok and out_wm.exists():
                    _log_video_change(
                        out_wm.relative_to(ROOT).as_posix(), "preview",
                        f"Created watermarked approval preview ('{wm_text}') from {target.name}",
                        inherit_from=target.relative_to(ROOT).as_posix(),
                    )
                JM.update(jid_, status="done" if ok else "error",
                          stage="Saved to Preview (Watermark)!" if ok else "Preview failed",
                          progress=100 if ok else 0, result={"tail": tail, "out": out_wm.name})

            jid = JM.enqueue(jkey, f"Watermark Preview ({folder})", client, folder, _run_wm)
            self._send_json({"ok": True, "job_id": jid, "out": out_wm.name})
            return

        if parsed.path == "/api/open-folder":
            proj = resolve_project(folder, client=client, must_exist=False)
            which = str(data.get("which") or "raw").lower()
            target = _bucket_dir(proj, which)
            target.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
            self._send_json({"ok": True, "path": str(target)})
            return

        if parsed.path == "/api/open-in-editor":
            editor = str(data.get("editor") or "").lower().strip()
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None:
                self._send_json({"error": "Invalid media file."}, 403)
                return
            tc = toolchain_runner.probe_toolchain()
            hit = next((x for x in tc["items"] if x["id"] == editor and x["installed"] and x["path"]), None)
            if not hit:
                self._send_json({"error": f"{editor.title()} is not installed on this PC."}, 404)
                return
            subprocess.Popen([hit["path"], str(target)], creationflags=_NO_WIN)
            _log_video_change(_norm_rel(target.relative_to(ROOT).as_posix()), "handoff", f"Opened in {hit['name']}")
            self._send_json({"ok": True, "editor": hit["name"], "file": target.name})
            return

        if parsed.path == "/api/ai/config":
            try:
                cfg = ai_router.save_config(data)
                self._send_json({"ok": True, "config": cfg})
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if parsed.path == "/api/ai/clear-key":
            pid = str(data.get("provider") or "").strip() or None
            self._send_json({"ok": True, "config": ai_router.clear_key(pid)})
            return

        if parsed.path == "/api/ai/test":
            pid = str(data.get("provider") or "").strip() or None
            res = ai_router.test_connection(pid)
            self._send_json(res, 200 if res.get("ok") else 400)
            return

        if parsed.path == "/api/ai/usage/refresh":
            pid = str(data.get("provider") or "").strip() or None
            self._send_json(ai_router.fetch_provider_quota(pid))
            return

        if parsed.path == "/api/ai/usage/reset":
            pid = str(data.get("provider") or "").strip() or None
            summary = ai_usage.reset_stats(pid)
            self._send_json({"ok": True, "usage_summary": summary, "config": ai_router.get_public_config()})
            return

        if parsed.path == "/api/stock/config":
            self._send_json({"ok": True, "config": stock_media.save_config(data)})
            return

        if parsed.path == "/api/stock/clear-key":
            pid = str(data.get("provider") or "").strip()
            self._send_json({"ok": True, "config": stock_media.clear_key(pid)})
            return

        if parsed.path == "/api/stock/test":
            pid = str(data.get("provider") or "").strip()
            res = stock_media.test_provider(pid)
            self._send_json(res, 200 if res.get("ok") else 400)
            return

        if parsed.path == "/api/style/learn":
            rel_opt = str(data.get("path") or "").strip()
            custom_notes = data.get("custom_notes")
            skey = f"{client}/style_learn"
            if JM.has_active(skey):
                self._send_json({"error": "Style learning is already running for this client."}, 409)
                return
            vid_list: list[Path] | None = None
            if rel_opt:
                tp = resolve_safe_media(rel_opt, CLIENT_ONLY_ROOTS)
                if tp is None or tp.suffix.lower() not in VIDEO_EXTS:
                    self._send_json({"error": "Invalid reference video file."}, 403)
                    return
                vid_list = [tp]

            def _run_learn(jid_: str) -> None:
                JM.update(jid_, progress=20, stage="Analyzing reference color, cuts, pacing & audio...")
                try:
                    res = style_learner.learn_client_style(
                        client,
                        video_paths=vid_list,
                        custom_notes=str(custom_notes) if custom_notes is not None else None,
                    )
                    pref = res.get("preferences") or {}
                    JM.update(
                        jid_, status="done", progress=100,
                        stage="Client style learned & saved!",
                        log=f"STYLE_LEARNED_OK: {pref.get('auto_summary', '')}",
                        result={"preferences": pref},
                    )
                except Exception as exc:
                    JM.update(jid_, status="error", progress=0, stage=f"Learn failed: {exc}", log=f"ERROR: {exc}")

            jid = JM.enqueue(skey, f"Learn Style ({client})", client, "style_references", _run_learn)
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/style/save-notes":
            p = style_learner.learned_style_path(client)
            cur = style_learner.load_learned_style(client) or {"client": client, "preferences": {}}
            cur["custom_notes"] = str(data.get("custom_notes") or "").strip()
            cur["updated_at"] = time.strftime("%Y-%m-%d %H:%M")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
            self._send_json({"ok": True, "style": cur})
            return

        if parsed.path == "/api/style/clear":
            p = style_learner.learned_style_path(client)
            p.unlink(missing_ok=True)
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/start-edit":
            rel = str(data.get("path") or "")
            prompt_txt = str(data.get("prompt") or "Clean modern video with crisp clarity and clear voice").strip()
            apply_learned = bool(data.get("apply_learned_style", True))
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid source video file."}, 403)
                return
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            sys.path.insert(0, str(SRC / "core"))
            from director import direct_prompt
            plan = direct_prompt(prompt_txt)
            learned = style_learner.load_learned_style(client) if apply_learned else {}
            l_prefs = (learned.get("preferences") or {}) if apply_learned else {}
            # Resolve original raw source if user clicked "Changes" on an existing preview
            orig_source = target
            parent_ver = versioning.extract_version(target.name)
            side_in = target.with_suffix(".meta.json")
            min_ver = 1
            if side_in.exists():
                try:
                    old_meta = json.loads(side_in.read_text(encoding="utf-8"))
                    cand = resolve_safe_media(str(old_meta.get("source_rel") or ""), CLIENT_ONLY_ROOTS)
                    if cand is not None:
                        orig_source = cand
                    parent_ver = int(old_meta.get("version") or parent_ver or 1)
                    min_ver = parent_ver + 1
                except Exception:
                    pass
            elif parent_ver:
                min_ver = parent_ver + 1

            cuts_dir = proj.merged_dir / proj.project
            prev_dir = proj.previews_dir / proj.project
            # Guaranteed unique v1/v2/v3 across Cuts, Previews & Final — NEVER overwrites!
            base_stem, version_num, clean_out, prev_out = versioning.allocate_edit_pair(
                orig_source, cuts_dir, prev_dir, proj.deliveries_dir, min_version=min_ver
            )
            scenes_dir = proj.scenes_dir / f"{base_stem}_v{version_num}_scenes"
            side_out = prev_out.with_suffix(".meta.json")
            # Agentic Mode (7-Agent Crew + Vision QA + Self-Healing) is ALWAYS ON
            agentic_mode = True
            lut_name = str(l_prefs.get("lut") or (plan.get("color_grading") or {}).get("lut") or "")
            lut_path = LUTS_DIR / lut_name if lut_name else None
            clarity_val = float(data.get("clarity") or l_prefs.get("clarity") or 0.14)
            fix_exp = bool(data.get("fix_exposure", l_prefs.get("fix_exposure", True)))
            target_lufs = float(l_prefs.get("target_lufs") or -14.0)
            enable_split = bool(data.get("split_scenes", True))
            enable_elements = bool(data.get("enable_elements", True))
            enable_broll = bool(data.get("enable_broll", True))
            enable_sfx = bool(data.get("enable_sfx", True))
            enable_captions = bool(data.get("enable_captions", True))
            enable_bar = bool(data.get("enable_progress_bar", True))
            music_mode = str(data.get("music_track") or "auto").strip()
            ep_title_in = str(data.get("title") or "").strip()
            raw_custom_edl = str(data.get("custom_edl_json") or "").strip()
            custom_edl_obj = None
            if raw_custom_edl:
                try:
                    custom_edl_obj = ai_router.parse_custom_edl(raw_custom_edl, source_label="web_ai")
                    if not custom_edl_obj:
                        self._send_json({"error": "Pasted AI Plan JSON must include a non-empty 'scenes' list."}, 400)
                        return
                except Exception as exc:
                    self._send_json({"error": f"Invalid AI Plan JSON: {exc}"}, 400)
                    return

            # Resolve optional prompt attachments (images, B-roll video, music track, brief docs)
            prio_broll: list[Path] = []
            prio_music: Path | None = None
            brief_notes_parts: list[str] = []
            for a in (data.get("attachments") or []):
                if not isinstance(a, dict):
                    continue
                ap = resolve_safe_media(str(a.get("rel") or ""), CLIENT_ONLY_ROOTS)
                if ap is None:
                    continue
                ext = ap.suffix.lower()
                if ext in IMAGE_EXTS or ext in VIDEO_EXTS:
                    prio_broll.append(ap)
                elif ext in {".mp3", ".wav", ".m4a"} and prio_music is None:
                    prio_music = ap
                elif ext in {".txt", ".md", ".json"}:
                    try:
                        brief_notes_parts.append(f"[{ap.name}]\n{ap.read_text(encoding='utf-8')[:900]}")
                    except Exception:
                        pass
            brief_notes_txt = "\n\n".join(brief_notes_parts)
            pacing_pref = str(data.get("pacing") or "auto").strip().lower()
            if pacing_pref == "auto":
                pacing_pref = str(l_prefs.get("pacing") or plan.get("edit_style") or "auto")
            # Keep "auto" smart — inherit client's learned style (normalized) when enabled!
            tx_raw = str(data.get("transition_style") or "auto").strip().lower()
            cap_raw = str(data.get("caption_style") or "auto").strip().lower()
            cam_raw = str(data.get("camera_style") or "auto").strip().lower()
            _tx_norm = {"crisp_hard_cut": "hard_cut", "clean_cut": "hard_cut", "smooth_dissolve": "dissolve"}
            tx_pref = _tx_norm.get(tx_raw, tx_raw)
            if tx_pref == "auto" and l_prefs.get("transition_style"):
                tx_pref = _tx_norm.get(str(l_prefs["transition_style"]).lower(), str(l_prefs["transition_style"]).lower())
            cap_pref = cap_raw if cap_raw != "auto" else str(l_prefs.get("caption_style") or "auto").strip().lower()
            cap_place_raw = str(data.get("caption_placement") or "auto").strip().lower()
            cap_place_pref = cap_place_raw if cap_place_raw != "auto" else str(l_prefs.get("caption_placement") or "auto").strip().lower()
            cam_pref = cam_raw if cam_raw != "auto" else str(l_prefs.get("camera_style") or "auto").strip().lower()
            style_note = str(l_prefs.get("auto_summary") or "")
            if learned.get("custom_notes"):
                style_note = (style_note + " " + str(learned["custom_notes"])).strip()
            biz_summary = ""
            accent_hex = "#f5c96a"
            bp_file = proj.client_dir / "brand.json"
            if bp_file.exists():
                try:
                    bdata = json.loads(bp_file.read_text(encoding="utf-8"))
                    biz_summary = brand_kit.format_business_summary(bdata)
                    accent_hex = str(bdata.get("brand_color") or bdata.get("accent_color") or bdata.get("accent") or accent_hex)
                except Exception:
                    pass
            wm_text = str(data.get("watermark") or "DRAFT - APPROVAL COPY").strip() or "DRAFT - APPROVAL COPY"

            def _run_start_edit(jid_: str) -> None:
                JM.update(jid_, progress=6, stage="[1/5] AI Ensemble analyzing prompt, business & creative layers...")
                ens_prompt = f"Video editing direction: '{prompt_txt}'."
                if biz_summary:
                    ens_prompt += f" Business context: {biz_summary}."
                if style_note:
                    ens_prompt += f" Client brand context: {style_note}"
                ens = ai_router.run_ensemble(ens_prompt + " Give 2 concise production notes.", system="You are a concise film editor.")
                ai_notes = ens.get("notes") or []
                if style_note:
                    JM.update(jid_, log=f"STYLE_CONTEXT: {style_note}")
                if ai_notes:
                    JM.update(jid_, log=f"AI_ENSEMBLE ({len(ens.get('enabled', []))} models): {ai_notes[0]['provider']} replied.")

                scene_manifest: dict[str, Any] = {}
                agent_report: dict[str, Any] = {}
                tail_pol = ""
                try:
                    if agentic_mode:
                        JM.update(jid_, progress=12, stage="[Agentic Crew] Starting 7-agent self-healing workflow...")
                        scene_manifest, agent_report = agent_crew.run_agentic_edit(
                            orig_source,
                            scenes_dir,
                            clean_out,
                            prompt=prompt_txt,
                            pacing=pacing_pref,
                            transition_style=tx_pref,
                            caption_style=cap_pref,
                            caption_placement=cap_place_pref,
                            camera_style=cam_pref,
                            music_mode=music_mode,
                            lut_path=lut_path if (lut_path and lut_path.exists()) else None,
                            clarity=clarity_val,
                            fix_exposure=fix_exp,
                            target_lufs=target_lufs,
                            enable_split=enable_split,
                            enable_elements=enable_elements,
                            enable_broll=enable_broll,
                            enable_sfx=enable_sfx,
                            enable_captions=enable_captions,
                            enable_progress_bar=enable_bar,
                            episode_title=ep_title_in,
                            accent_hex=accent_hex,
                            client_dir=proj.client_dir,
                            ep_raw_dir=proj.raw_dir,
                            analysis_dir=proj.analysis_dir,
                            custom_edl=custom_edl_obj,
                            priority_broll_paths=prio_broll,
                            priority_music_path=prio_music,
                            brief_notes=brief_notes_txt,
                            business_summary=biz_summary,
                            max_passes=2,
                            log_cb=lambda msg: JM.update(jid_, log=msg),
                            progress_cb=lambda pct, msg: JM.update(jid_, progress=pct, stage=msg),
                        )
                    else:
                        scene_manifest = scene_builder.build_multi_scene_edit(
                            orig_source,
                            scenes_dir,
                            clean_out,
                            prompt=prompt_txt,
                            pacing=pacing_pref,
                            transition_style=tx_pref,
                            caption_style=cap_pref,
                            caption_placement=cap_place_pref,
                            camera_style=cam_pref,
                            music_mode=music_mode,
                            lut_path=lut_path if (lut_path and lut_path.exists()) else None,
                            clarity=clarity_val,
                            fix_exposure=fix_exp,
                            target_lufs=target_lufs,
                            enable_split=enable_split,
                            enable_elements=enable_elements,
                            enable_broll=enable_broll,
                            enable_sfx=enable_sfx,
                            enable_captions=enable_captions,
                            enable_progress_bar=enable_bar,
                            episode_title=ep_title_in,
                            accent_hex=accent_hex,
                            client_dir=proj.client_dir,
                            ep_raw_dir=proj.raw_dir,
                            analysis_dir=proj.analysis_dir,
                            custom_edl=custom_edl_obj,
                            priority_broll_paths=prio_broll,
                            priority_music_path=prio_music,
                            brief_notes=brief_notes_txt,
                            business_summary=biz_summary,
                            progress_cb=lambda pct, msg: JM.update(jid_, progress=pct, stage=msg),
                        )
                    ca = scene_manifest.get("creative_applied") or {}
                    JM.update(
                        jid_,
                        log=(
                            f"PLAN_ENGINE: {ca.get('plan_engine', 'local_script_matcher')}\n"
                            f"TOOLS_USED: {', '.join(ca.get('tools_used') or [])}\n"
                            f"CREATIVE_BUILT: {scene_manifest.get('scene_count', 1)} scenes | "
                            f"music={ca.get('music_track') or 'none'} sfx={ca.get('sfx_count', 0)} "
                            f"broll={len(ca.get('broll_used') or [])} elements={len(ca.get('elements_added') or [])} "
                            f"captions={ca.get('captions_groups', 0)} tx={','.join(ca.get('transitions_used') or [])}"
                        ),
                    )
                except Exception as exc:
                    tail_pol = str(exc)
                    JM.update(jid_, log=f"WARN scene_builder fallback: {exc}")
                    polish_cmd = [
                        py, str(SRC / "media" / "local_polish.py"),
                        str(orig_source),
                        str(clean_out),
                        "--clarity", f"{clarity_val:.2f}",
                    ]
                    if fix_exp:
                        polish_cmd.append("--fix-exposure")
                    if lut_path and lut_path.exists():
                        polish_cmd += ["--lut", str(lut_path)]
                    ok_pol, tail_pol = JM.run_cmd(jid_, polish_cmd, stage="[3/5] Single-pass clarity & color fallback")
                    if not ok_pol or not clean_out.exists():
                        shutil.copy2(str(orig_source), str(clean_out))

                JM.update(jid_, progress=90, stage="[5/5] Creating watermarked Preview...")
                ok_wm, tail_wm = JM.run_cmd(jid_, [
                    py, str(SRC / "agency" / "review_draft.py"),
                    "--input", str(clean_out), "--out", str(prev_out), "--text", wm_text,
                ], stage="[5/5] Watermarking approval preview")
                if ok_wm and prev_out.exists():
                    sc_count = int(scene_manifest.get("scene_count") or 1)
                    sc_method = str(scene_manifest.get("method") or "single_pass")
                    sc_txs = scene_manifest.get("transitions_used") or []
                    sc_mf_rel = str(scene_manifest.get("manifest_rel") or "")
                    ca = scene_manifest.get("creative_applied") or {}
                    meta_payload = {
                        "version": version_num,
                        "parent_version": parent_ver,
                        "agentic_mode": agentic_mode,
                        "agent_report": agent_report,
                        "caption_style": ca.get("captions_style") or cap_pref,
                        "caption_placement": ca.get("captions_placement") or cap_place_pref,
                        "camera_style": ca.get("camera_style") or cam_pref,
                        "prompt": prompt_txt,
                        "applied_learned_style": bool(l_prefs),
                        "plan_label": plan.get("label", ""),
                        "lut": str(scene_manifest.get("lut") or lut_name),
                        "clarity": clarity_val,
                        "target_lufs": target_lufs,
                        "scene_count": sc_count,
                        "scene_method": sc_method,
                        "transitions_used": sc_txs,
                        "creative_applied": ca,
                        "scenes_manifest_rel": sc_mf_rel,
                        "ai_models": ens.get("enabled", ["local_builtin"]),
                        "ai_notes": ai_notes,
                        "source_rel": orig_source.relative_to(ROOT).as_posix(),
                        "clean_rel": clean_out.relative_to(ROOT).as_posix(),
                        "preview_rel": prev_out.relative_to(ROOT).as_posix(),
                        "created_at": time.strftime("%Y-%m-%d %H:%M"),
                    }
                    side_out.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
                    clean_out.with_suffix(".meta.json").write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
                    src_rel_norm = _norm_rel(orig_source.relative_to(ROOT).as_posix())
                    clean_rel_norm = _norm_rel(clean_out.relative_to(ROOT).as_posix())
                    prev_rel_norm = _norm_rel(prev_out.relative_to(ROOT).as_posix())
                    tx_label = ", ".join(sc_txs) if sc_txs else "hard cut"
                    extras = []
                    if ca.get("music_track"):
                        extras.append(f"music {ca['music_track']}")
                    if ca.get("sfx_count"):
                        extras.append(f"{ca['sfx_count']} SFX")
                    if ca.get("broll_used"):
                        extras.append(f"{len(ca['broll_used'])} B-roll/img")
                    if ca.get("elements_added"):
                        extras.append(f"{len(ca['elements_added'])} elements")
                    if ca.get("captions_groups"):
                        extras.append(f"{ca['captions_groups']} captions")
                    extras_txt = (", " + ", ".join(extras)) if extras else ""
                    ag_tag = ""
                    if agent_report.get("passes_run"):
                        vs = agent_report.get("vision_score")
                        ag_tag = f" | Agentic {agent_report['passes_run']}p" + (f" critic {vs}/100" if vs is not None else "")
                    edit_desc = (
                        f"Edit v{version_num} [{ca.get('plan_engine', 'local')}{ag_tag}] — \"{prompt_txt}\" "
                        f"({sc_count} scenes, tx: {tx_label}, LUT: {meta_payload['lut'] or 'auto'}{extras_txt})"
                    )
                    _log_video_change(prev_rel_norm, "edit" if version_num == 1 else "changes", edit_desc, inherit_from=src_rel_norm)
                    _log_video_change(clean_rel_norm, "edit" if version_num == 1 else "changes", edit_desc, inherit_from=src_rel_norm)
                    _log_video_change(src_rel_norm, "edit" if version_num == 1 else "changes", f"Produced {prev_out.name} ({sc_count} scenes{extras_txt}{ag_tag}): \"{prompt_txt}\"")
                    if sc_count > 1:
                        sc_note = f"Split into {sc_count} scenes ({sc_method}, avg {scene_manifest.get('avg_sec', 0)}s, tx: {tx_label}{extras_txt})"
                        _log_video_change(prev_rel_norm, "scenes", sc_note)
                        _log_video_change(clean_rel_norm, "scenes", sc_note)
                    JM.update(jid_, status="done", progress=100, stage=f"v{version_num} Preview ready ({sc_count} scenes{extras_txt}{ag_tag})!", result={"preview_rel": prev_rel_norm, "version": version_num, "scene_count": sc_count, "creative_applied": ca, "agent_report": agent_report})
                else:
                    JM.update(jid_, status="error", progress=0, stage="Preview render failed", result={"tail": tail_wm or tail_pol})

            mode_lbl = "Agentic v" if agentic_mode else "Edit v"
            jid = JM.enqueue(jkey, f"Start {mode_lbl}{version_num} ({folder})", client, folder, _run_start_edit)
            self._send_json({"ok": True, "job_id": jid, "version": version_num, "agentic_mode": agentic_mode, "plan": plan, "learned_applied": bool(l_prefs)})
            return

        if parsed.path == "/api/finalize-preview":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid preview video file."}, 403)
                return
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            clean_src = target
            src_meta: dict[str, Any] = {}
            side = target.with_suffix(".meta.json")
            if side.exists():
                try:
                    src_meta = json.loads(side.read_text(encoding="utf-8"))
                    cand = resolve_safe_media(str(src_meta.get("clean_rel") or src_meta.get("source_rel") or ""), CLIENT_ONLY_ROOTS)
                    if cand is not None:
                        clean_src = cand
                except Exception:
                    pass
            pref_ver = int(src_meta["version"]) if str(src_meta.get("version") or "").isdigit() else None
            _base_stem, fin_ver, final_out = versioning.allocate_final_path(target, proj.deliveries_dir, preferred_version=pref_ver)
            thumb_dir = proj.deliveries_dir / "thumbnails"
            thumb_dir.mkdir(parents=True, exist_ok=True)
            title = str(data.get("title") or proj.project.replace("_", " ").upper()).strip()
            subtitle = str(data.get("subtitle") or "").strip()
            accent = str(data.get("accent") or "").strip()

            def _run_finalize(jid_: str) -> None:
                JM.update(jid_, progress=25, stage="[1/2] Exporting clean unwatermarked Final Export...")
                shutil.copy2(str(clean_src), str(final_out))
                JM.update(jid_, progress=60, log=f"FINAL_EXPORT_OK: {final_out.name}", stage="[2/2] Auto-generating 3 best thumbnails...")
                th_cmd = [
                    py, str(SRC / "agency" / "thumbnail_maker.py"),
                    "--video", str(final_out), "--title", title,
                    "--subtitle", subtitle, "--client", client, "--project", folder,
                    "--out-dir", str(thumb_dir),
                ]
                if accent:
                    th_cmd += ["--accent", accent]
                ok_th, tail_th = JM.run_cmd(jid_, th_cmd, stage="[2/2] Extracting top 3 face-scored thumbnails")
                # Pick first generated thumbnail as default episode cover if none set
                cover = thumb_dir / "episode_cover.jpg"
                if ok_th and not cover.exists():
                    cands = sorted(p for p in thumb_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS and "SHEET" not in p.name.upper())
                    if cands:
                        shutil.copy2(str(cands[0]), str(cover))
                final_rel = final_out.relative_to(ROOT).as_posix()
                if src_meta:
                    fin_meta = {**src_meta, "version": fin_ver, "final_rel": final_rel, "finalized_at": time.strftime("%Y-%m-%d %H:%M")}
                    final_out.with_suffix(".meta.json").write_text(json.dumps(fin_meta, indent=2), encoding="utf-8")
                _log_video_change(
                    final_rel, "final",
                    f"Finalized v{fin_ver} clean export (Title: '{title}') + {'3 auto thumbnails' if ok_th else 'no thumbs'}",
                    inherit_from=target.relative_to(ROOT).as_posix(),
                )
                JM.update(
                    jid_,
                    status="done",
                    progress=100,
                    stage=f"v{fin_ver} Final Export + 3 Thumbnails Ready!" if ok_th else f"v{fin_ver} Final Export Ready (thumbs warned)",
                    result={"final_rel": final_rel, "version": fin_ver, "tail": tail_th},
                )

            jid = JM.enqueue(jkey, f"Final Export v{fin_ver} ({folder})", client, folder, _run_finalize)
            self._send_json({"ok": True, "job_id": jid, "version": fin_ver, "out": final_out.name})
            return

        if parsed.path == "/api/thumbnails/generate":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid video file for thumbnails."}, 403)
                return
            if JM.has_active(jkey):
                self._send_json({"error": f"Job already running/queued for '{jkey}'."}, 409)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            thumb_dir = proj.deliveries_dir / "thumbnails"
            thumb_dir.mkdir(parents=True, exist_ok=True)
            title = str(data.get("title") or proj.project.replace("_", " ").upper()).strip()
            subtitle = str(data.get("subtitle") or "").strip()
            accent = str(data.get("accent") or "").strip()
            cmd = [
                py, str(SRC / "agency" / "thumbnail_maker.py"),
                "--video", str(target), "--title", title,
                "--subtitle", subtitle, "--client", client, "--project", folder,
                "--out-dir", str(thumb_dir),
            ]
            if accent:
                cmd += ["--accent", accent]

            def _run_th(jid_: str) -> None:
                ok, tail = JM.run_cmd(jid_, cmd, stage="Generating 3 best thumbnails")
                JM.update(jid_, status="done" if ok else "error", progress=100 if ok else 0,
                          stage="Thumbnails ready!" if ok else "Thumbnail generation failed", result={"tail": tail})

            jid = JM.enqueue(jkey, f"Generate Thumbnails ({folder})", client, folder, _run_th)
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/thumbnails/select":
            rel = str(data.get("path") or "")
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in IMAGE_EXTS:
                self._send_json({"error": "Invalid thumbnail image."}, 403)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            thumb_dir = proj.deliveries_dir / "thumbnails"
            thumb_dir.mkdir(parents=True, exist_ok=True)
            cover = thumb_dir / "episode_cover.jpg"
            try:
                from PIL import Image
                Image.open(target).convert("RGB").save(cover, "JPEG", quality=92)
            except Exception:
                shutil.copy2(str(target), str(cover))
            self._send_json({"ok": True, "cover_rel": cover.relative_to(ROOT).as_posix()})
            return

        if parsed.path == "/api/ai/ollama-models":
            url = str(data.get("base_url") or "http://127.0.0.1:11434")
            self._send_json(ai_router.list_ollama_models(url))
            return

        if parsed.path == "/api/ai/refresh-models":
            pid = str(data.get("provider") or "").strip() or None
            auto_sel = bool(data.get("auto_select", True))
            self._send_json(ai_router.refresh_latest_models(pid, auto_select=auto_sel))
            return

        if parsed.path == "/api/ai/prepare-web-prompt":
            rel = str(data.get("path") or "")
            prompt_txt = str(data.get("prompt") or "Clean professional cinematic edit").strip()
            target = resolve_safe_media(rel, CLIENT_ONLY_ROOTS)
            if target is None or target.suffix.lower() not in VIDEO_EXTS:
                self._send_json({"error": "Invalid source video file."}, 403)
                return
            proj = resolve_project(folder, client=client, must_exist=False).ensure()
            # Resolve original raw source if clicked on a preview
            orig_source = target
            side_in = target.with_suffix(".meta.json")
            if side_in.exists():
                try:
                    om = json.loads(side_in.read_text(encoding="utf-8"))
                    cand = resolve_safe_media(str(om.get("source_rel") or ""), CLIENT_ONLY_ROOTS)
                    if cand is not None:
                        orig_source = cand
                except Exception:
                    pass
            info = scene_builder._probe_video(orig_source)
            tmp_ov = proj.analysis_dir / "_web_bridge_tmp"
            tmp_ov.mkdir(parents=True, exist_ok=True)
            segs, _ = scene_builder._load_or_transcribe_script(orig_source, proj.analysis_dir, tmp_ov)
            shutil.rmtree(tmp_ov, ignore_errors=True)
            b_pool = scene_builder._discover_client_broll(proj.client_dir, proj.raw_dir, orig_source, set(), limit=16)
            att_in = data.get("attachments") or []
            att_names: list[str] = []
            notes_parts: list[str] = []
            for a in att_in if isinstance(att_in, list) else []:
                ap = resolve_safe_media(str(a.get("rel") or ""), CLIENT_ONLY_ROOTS)
                if ap is not None:
                    att_names.append(ap.name)
                    if ap.suffix.lower() in {".txt", ".md", ".json"}:
                        try:
                            notes_parts.append(f"[{ap.name}]\n{ap.read_text(encoding='utf-8')[:800]}")
                        except Exception:
                            pass
            biz_summary = ""
            bp_file = proj.client_dir / "brand.json"
            if bp_file.exists():
                try:
                    biz_summary = brand_kit.format_business_summary(json.loads(bp_file.read_text(encoding="utf-8")))
                except Exception:
                    pass
            web_prompt = ai_router.build_web_bridge_prompt(
                segs,
                [p.name for p in b_pool],
                prompt_txt,
                float(info.get("duration") or 0.0),
                business_summary=biz_summary,
                brief_notes="\n".join(notes_parts),
                attached_files=att_names,
            )
            self._send_json({
                "ok": True,
                "prompt_text": web_prompt,
                "script_segments": len(segs),
                "broll_count": len(b_pool),
                "attached_count": len(att_names),
            })
            return

        if parsed.path == "/api/system/update":
            target = str(data.get("target") or "all").strip().lower()
            valid = {"all", "repo", "python", "hyperframes", "tools", "models"}
            if target not in valid:
                self._send_json({"error": f"Unknown update target '{target}'."}, 400)
                return
            ukey = f"system/update_{target}"
            if JM.has_active(ukey) or JM.has_active("system/update_all"):
                self._send_json({"error": "An update job is already running in the background."}, 409)
                return

            def _run_update(jid_: str) -> None:
                steps: list[tuple[str, list[str]]] = []
                if target in ("all", "repo") and (ROOT / ".git").exists():
                    steps.append(("Checking repo for new features (git pull)", ["git", "-C", str(ROOT), "pull", "--ff-only"]))
                if target in ("all", "python"):
                    reqs = [
                        str(ROOT / r)
                        for r in ("requirements-core.txt", "requirements-transcribe.txt", "requirements-cutout.txt", "requirements-audio.txt")
                        if (ROOT / r).exists()
                    ]
                    for rf in reqs:
                        steps.append((f"Updating {Path(rf).stem}", [py, "-m", "pip", "install", "--quiet", "--upgrade", "-r", rf]))
                if target in ("all", "hyperframes"):
                    npm_exe = shutil.which("npm") or shutil.which("npm.cmd")
                    if npm_exe:
                        steps.append(("Updating HyperFrames CLI", [npm_exe, "install", "-g", "hyperframes@latest"]))
                if target in ("all", "tools"):
                    if shutil.which("yt-dlp"):
                        steps.append(("Updating yt-dlp", ["yt-dlp", "-U"]))
                    if os.name == "nt" and shutil.which("winget"):
                        steps.append(("Checking FFmpeg update", ["winget", "upgrade", "--id", "Gyan.FFmpeg", "--silent", "--accept-source-agreements", "--accept-package-agreements"]))
                if target in ("all", "models") and (ROOT / "src" / "core" / "download_assets.py").exists():
                    steps.append(("Checking free CC0 models", [py, str(ROOT / "src" / "core" / "download_assets.py"), "--minimal"]))

                if not steps:
                    JM.update(jid_, status="done", stage="Everything already up to date", progress=100, log="No update steps needed.")
                    return

                warns = 0
                for idx, (label, cmd) in enumerate(steps, 1):
                    pct = int(((idx - 1) / len(steps)) * 90) + 5
                    JM.update(jid_, progress=pct)
                    ok, tail = JM.run_cmd(jid_, cmd, stage=f"[{idx}/{len(steps)}] {label}")
                    # winget returns non-zero when a tool is already on the latest version
                    benign_up_to_date = (not ok) and ("winget" in cmd[0].lower()) and any(
                        p in tail.lower() for p in ("no newer package versions", "no available upgrade", "no applicable update")
                    )
                    if benign_up_to_date:
                        JM.update(jid_, log="Already on latest version.")
                    elif not ok:
                        warns += 1
                        JM.update(jid_, log=f"WARN: '{label}' returned non-zero (skipped safely).")
                if target == "all" and warns == 0:
                    st_file = CLIENTS_DIR / ".ovs_updates_state.json"
                    st_file.parent.mkdir(parents=True, exist_ok=True)
                    st_file.write_text(json.dumps({
                        "version": STUDIO_VERSION,
                        "all_ok": True,
                        "last_updated_at": time.strftime("%Y-%m-%d %H:%M"),
                    }, indent=2), encoding="utf-8")
                JM.update(
                    jid_,
                    status="done",
                    stage="Already up to date!" if warns == 0 else f"Updated with {warns} warning(s)",
                    progress=100,
                )

            jid = JM.enqueue(ukey, f"Update: {target}", "system", "updates", _run_update)
            self._send_json({"ok": True, "job_id": jid, "target": target})
            return

        if parsed.path == "/api/direct":
            sys.path.insert(0, str(SRC / "core"))
            from director import direct_prompt
            prompt_txt = str(data.get("prompt") or "")
            plan = direct_prompt(prompt_txt)
            learned = style_learner.load_learned_style(client) if data.get("client") else {}
            l_prefs = learned.get("preferences") or {}
            biz_summary = ""
            if data.get("client"):
                bp_file = CLIENTS_DIR / client / "brand.json"
                if bp_file.exists():
                    try:
                        biz_summary = brand_kit.format_business_summary(json.loads(bp_file.read_text(encoding="utf-8")))
                    except Exception:
                        pass
            ens_prompt = f"Give 2 short practical editing tips for this video direction: '{prompt_txt}'."
            if biz_summary:
                plan["business_context"] = biz_summary
                ens_prompt += f" Business context: {biz_summary}."
            if l_prefs.get("auto_summary"):
                plan["client_learned_style"] = l_prefs
                ens_prompt += f" Client style profile: {l_prefs['auto_summary']}"
            ens = ai_router.run_ensemble(ens_prompt + " Under 40 words.", system="You are a concise film editor.")
            plan["ai_models_enabled"] = ens.get("enabled", ["local_builtin"])
            plan["ai_notes"] = ens.get("notes", [])
            self._send_json({"ok": True, "plan": plan})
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
    """Automatically queue installation ONLY if install stamp is missing (runs silently)."""
    if INSTALL_STAMP.exists():
        return
    deps = _probe_deps()
    req_for = {
        "faster_whisper": "requirements-transcribe.txt",
        "rembg": "requirements-cutout.txt",
        "librosa": "requirements-audio.txt",
    }
    missing = [req for mod, req in req_for.items() if not deps.get(mod) and (ROOT / req).exists()]
    if not missing:
        INSTALL_STAMP.parent.mkdir(parents=True, exist_ok=True)
        INSTALL_STAMP.write_text(f"installed=v{STUDIO_VERSION}\n", encoding="utf-8")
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
    try:
        import sqlite3
        db_p = CLIENTS_DIR / ".ovs_jobs.db"
        if db_p.exists():
            with sqlite3.connect(str(db_p)) as conn:
                conn.execute("UPDATE jobs SET status='cancelled', stage='Interrupted by restart' WHERE status IN ('running','queued')")
                conn.commit()
    except Exception:
        pass
    try:
        bf = _backfill_history_from_disk()
        if bf:
            print(f"History synced: backfilled {bf} change event(s) from scores/previews/scenes.")
    except Exception:
        pass
    if not no_auto:
        _auto_install_missing_on_boot()
    srv = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    print(f"Open Video Studio v{STUDIO_VERSION} running at http://127.0.0.1:{port} (max upload: {MAX_UPLOAD_MB} MB)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
