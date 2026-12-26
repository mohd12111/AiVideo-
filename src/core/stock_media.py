#!/usr/bin/env python3
"""
Open Video Studio v6.10.0 — Free Commercial-Safe Stock Photo & Video API Client.
Supports:
  - Pexels API   (Free Photos + 4K/HD Videos — 200 req/hr, 20,000 req/mo)
  - Pixabay API  (Free Photos + Videos — 100 req/min)
  - Unsplash API (Free High-Res Photos — 50 req/hr)

Keys stay strictly local inside gitignored `clients/.ovs_stock_config.json`.
Downloaded B-roll clips are cached inside `clients/<client>/assets/broll/` with
full attribution saved in `stock_licenses.json` for safe commercial agency use.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "clients" / ".ovs_stock_config.json"

PROVIDERS: dict[str, dict[str, Any]] = {
    "pexels": {
        "name": "Pexels (Free Photos + 4K Videos)",
        "media_types": "photos_and_videos",
        "key_url": "https://www.pexels.com/api/",
        "key_steps": [
            "Open pexels.com/api and sign in or create a free Pexels account.",
            "Click 'Your API Key' (or 'Get Started') and fill in a short project name (e.g. Open Video Studio).",
            "Copy the generated API key immediately, paste it here, and click Save & Connect.",
        ],
        "free_limit": "200 req/hr · 20,000/mo",
    },
    "pixabay": {
        "name": "Pixabay (Free Photos + Videos)",
        "media_types": "photos_and_videos",
        "key_url": "https://pixabay.com/api/docs/",
        "key_steps": [
            "Open pixabay.com/api/docs and sign in to a free Pixabay account.",
            "Scroll down to the 'Parameters' section — your personal API key is shown directly next to 'key'.",
            "Copy that key, paste it here, and click Save & Connect.",
        ],
        "free_limit": "100 req/min",
    },
    "unsplash": {
        "name": "Unsplash (Free High-Res Photos)",
        "media_types": "photos_only",
        "key_url": "https://unsplash.com/developers",
        "key_steps": [
            "Open unsplash.com/developers and sign in with a free Unsplash account.",
            "Click 'Your Apps' -> 'New Application', accept terms, and enter a short name.",
            "Copy the 'Access Key', paste it here, and click Save & Connect.",
        ],
        "free_limit": "50 req/hr (demo tier)",
    },
}


def _default_cfg() -> dict[str, Any]:
    return {"entries": {pid: {"enabled": False, "api_key": ""} for pid in PROVIDERS}}


def _mask_key(key: str) -> str:
    if not key:
        return ""
    return "*" * len(key) if len(key) <= 6 else f"{'*' * 8}{key[-4:]}"


def load_config() -> dict[str, Any]:
    cfg = _default_cfg()
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict) and isinstance(saved.get("entries"), dict):
                for pid, ent in saved["entries"].items():
                    if pid in cfg["entries"] and isinstance(ent, dict):
                        cfg["entries"][pid].update(ent)
    except Exception:
        pass
    return cfg


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    entries: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        ent = cfg["entries"].get(pid, {})
        raw_key = str(ent.get("api_key") or "")
        entries[pid] = {
            "enabled": bool(ent.get("enabled")),
            "has_key": bool(raw_key),
            "api_key_masked": _mask_key(raw_key),
            "name": meta["name"],
            "media_types": meta["media_types"],
            "key_url": meta["key_url"],
            "key_steps": list(meta["key_steps"]),
            "free_limit": meta["free_limit"],
        }
    active = [p for p, e in entries.items() if e["enabled"] and e["has_key"]]
    return {
        "active_providers": active,
        "active_count": len(active),
        "entries": entries,
        "storage": "clients/.ovs_stock_config.json (local only, gitignored)",
    }


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    if isinstance(data.get("entries"), dict):
        for pid, ent in data["entries"].items():
            if pid not in PROVIDERS or not isinstance(ent, dict):
                continue
            cur = cfg["entries"][pid]
            if "enabled" in ent:
                cur["enabled"] = bool(ent["enabled"])
            if ent.get("clear_key"):
                cur["api_key"] = ""
                cur["enabled"] = False
            elif ent.get("api_key"):
                nk = str(ent["api_key"]).strip()
                if nk and not nk.startswith("****"):
                    cur["api_key"] = nk
                    cur["enabled"] = True
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def clear_key(provider_id: str) -> dict[str, Any]:
    cfg = load_config()
    if provider_id in cfg["entries"]:
        cfg["entries"][provider_id]["api_key"] = ""
        cfg["entries"][provider_id]["enabled"] = False
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    hdrs = {"User-Agent": "open-video-studio/6.10"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_provider(pid: str) -> dict[str, Any]:
    cfg = load_config()
    ent = cfg["entries"].get(pid, {})
    key = str(ent.get("api_key") or "").strip()
    if not key:
        return {"ok": False, "provider": pid, "error": "Missing API key — paste your key and click Save & Connect."}
    try:
        if pid == "pexels":
            data = _http_get_json("https://api.pexels.com/v1/search?query=nature&per_page=1", headers={"Authorization": key})
            ok = isinstance(data.get("photos"), list)
        elif pid == "pixabay":
            q = urllib.parse.urlencode({"key": key, "q": "nature", "per_page": 3})
            data = _http_get_json(f"https://pixabay.com/api/?{q}")
            ok = isinstance(data.get("hits"), list)
        elif pid == "unsplash":
            data = _http_get_json("https://api.unsplash.com/search/photos?query=nature&per_page=1", headers={"Authorization": f"Client-ID {key}"})
            ok = isinstance(data.get("results"), list)
        else:
            return {"ok": False, "provider": pid, "error": "Unknown stock provider."}
        return {"ok": ok, "provider": pid, "message": f"{pid}: Connected!"}
    except urllib.error.HTTPError as exc:
        msg = exc.read().decode("utf-8", errors="ignore")[:160]
        return {"ok": False, "provider": pid, "error": f"HTTP {exc.code}: {msg}"}
    except Exception as exc:
        return {"ok": False, "provider": pid, "error": str(exc)[:160]}


def _record_license(dest_dir: Path, filename: str, info: dict[str, Any]) -> None:
    lf = dest_dir / "stock_licenses.json"
    try:
        cur = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else {}
    except Exception:
        cur = {}
    cur[filename] = {**info, "downloaded_at": time.strftime("%Y-%m-%d %H:%M")}
    try:
        lf.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def _download_file(url: str, out_path: Path, timeout: int = 35) -> bool:
    tmp = out_path.with_suffix(out_path.suffix + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "open-video-studio/6.10"})
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
        if tmp.exists() and tmp.stat().st_size > 2000:
            tmp.replace(out_path)
            return True
    except Exception:
        pass
    tmp.unlink(missing_ok=True)
    return False


def fetch_script_broll(
    query: str,
    dest_dir: Path,
    *,
    prefer_video: bool = True,
    orientation: str = "landscape",
) -> tuple[Path | None, str]:
    """Fetch & cache a single royalty-free stock video or photo matching a spoken script topic."""
    clean_q = re.sub(r"[^a-zA-Z0-9\s]", " ", (query or "").strip())
    clean_q = re.sub(r"\s+", " ", clean_q).strip()[:40]
    if len(clean_q) < 3:
        return None, ""
    slug = re.sub(r"[^a-z0-9]+", "_", clean_q.lower()).strip("_")[:28]
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Reuse cached stock file if already downloaded for this topic!
    for ext in (".mp4", ".jpg"):
        for hit in sorted(dest_dir.glob(f"stock_{slug}_*{ext}")):
            if hit.is_file() and hit.stat().st_size > 2000:
                return hit, f"cached stock ({hit.stem.split('_')[-1]})"

    cfg = load_config()
    active = [p for p in ("pexels", "pixabay", "unsplash") if cfg["entries"].get(p, {}).get("enabled") and cfg["entries"].get(p, {}).get("api_key")]
    if not active:
        return None, ""

    for pid in active:
        key = str(cfg["entries"][pid]["api_key"]).strip()
        try:
            # 1. Pexels (Video first, then Photo)
            if pid == "pexels":
                if prefer_video:
                    u = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode({'query': clean_q, 'per_page': 3, 'orientation': orientation})}"
                    data = _http_get_json(u, headers={"Authorization": key})
                    for v in (data.get("videos") or []):
                        files = [f for f in (v.get("video_files") or []) if f.get("file_type") == "video/mp4" and int(f.get("width") or 0) >= 640]
                        files.sort(key=lambda f: abs(int(f.get("width") or 0) - 1280))
                        if files and files[0].get("link"):
                            out = dest_dir / f"stock_{slug}_pexels.mp4"
                            if _download_file(files[0]["link"], out):
                                _record_license(dest_dir, out.name, {"provider": "pexels", "query": clean_q, "url": v.get("url", ""), "author": (v.get("user") or {}).get("name", ""), "license": "Pexels Free License"})
                                return out, f"Pexels video: '{clean_q}'"
                u = f"https://api.pexels.com/v1/search?{urllib.parse.urlencode({'query': clean_q, 'per_page': 2, 'orientation': orientation})}"
                data = _http_get_json(u, headers={"Authorization": key})
                for p in (data.get("photos") or []):
                    link = (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("large")
                    if link:
                        out = dest_dir / f"stock_{slug}_pexels.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {"provider": "pexels", "query": clean_q, "url": p.get("url", ""), "author": p.get("photographer", ""), "license": "Pexels Free License"})
                            return out, f"Pexels photo: '{clean_q}'"

            # 2. Pixabay (Video first, then Photo)
            elif pid == "pixabay":
                if prefer_video:
                    u = f"https://pixabay.com/api/videos/?{urllib.parse.urlencode({'key': key, 'q': clean_q, 'per_page': 3, 'safesearch': 'true'})}"
                    data = _http_get_json(u)
                    for v in (data.get("hits") or []):
                        vs = v.get("videos") or {}
                        link = (vs.get("medium") or vs.get("small") or {}).get("url")
                        if link:
                            out = dest_dir / f"stock_{slug}_pixabay.mp4"
                            if _download_file(link, out):
                                _record_license(dest_dir, out.name, {"provider": "pixabay", "query": clean_q, "url": v.get("pageURL", ""), "author": v.get("user", ""), "license": "Pixabay Content License"})
                                return out, f"Pixabay video: '{clean_q}'"
                u = f"https://pixabay.com/api/?{urllib.parse.urlencode({'key': key, 'q': clean_q, 'image_type': 'photo', 'per_page': 3, 'safesearch': 'true'})}"
                data = _http_get_json(u)
                for p in (data.get("hits") or []):
                    link = p.get("largeImageURL") or p.get("webformatURL")
                    if link:
                        out = dest_dir / f"stock_{slug}_pixabay.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {"provider": "pixabay", "query": clean_q, "url": p.get("pageURL", ""), "author": p.get("user", ""), "license": "Pixabay Content License"})
                            return out, f"Pixabay photo: '{clean_q}'"

            # 3. Unsplash (High-res Photos)
            elif pid == "unsplash":
                u = f"https://api.unsplash.com/search/photos?{urllib.parse.urlencode({'query': clean_q, 'per_page': 2, 'orientation': orientation})}"
                data = _http_get_json(u, headers={"Authorization": f"Client-ID {key}"})
                for p in (data.get("results") or []):
                    link = (p.get("urls") or {}).get("regular") or (p.get("urls") or {}).get("full")
                    if link:
                        out = dest_dir / f"stock_{slug}_unsplash.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {"provider": "unsplash", "query": clean_q, "url": (p.get("links") or {}).get("html", ""), "author": (p.get("user") or {}).get("name", ""), "license": "Unsplash Free License"})
                            return out, f"Unsplash photo: '{clean_q}'"
        except Exception:
            continue
    return None, ""
