#!/usr/bin/env python3
"""
Open Video Studio v6.11.0 — Free Commercial-Safe Stock Photo, Video & Audio Client.

Built-in ZERO-KEY providers (enabled by default — NO signup, NO API key needed):
  - Openverse  (WordPress CC0 / PDM / CC-BY high-res photos & ambient audio)
  - Wikimedia  (Wikimedia Commons high-res CC / Public Domain photos)
  - NASA       (Public-domain HD .mp4 videos & photos for science/space/engineering)

Optional API-KEY providers:
  - Coverr     (Official free stock HD/4K VIDEO REST API — 50 req/hr demo tier)
  - Unsplash   (Free high-res photos — 50 req/hr demo tier)
  - Pixabay    (Free photos + videos — existing key, 24h cache + 429 backoff)
  - Pexels     (Paused for new API keys — existing keys still work)

All keys stay strictly local inside gitignored `clients/.ovs_stock_config.json`.
API responses are cached locally for 24h inside gitignored `clients/.ovs_stock_cache/`
to prevent rate-limit (HTTP 429) errors. Downloaded media and attribution live inside
`clients/<client>/assets/broll/` (`stock_licenses.json`).
"""
from __future__ import annotations

import hashlib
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
CACHE_DIR = ROOT / "clients" / ".ovs_stock_cache"
CACHE_TTL_SEC = 24 * 3600
USER_AGENT = "OpenVideoStudio/6.11 (local desktop editor; +https://github.com/mohd12111/AiVideo-)"

# In-memory rate-limit cooldowns: provider_id -> unix timestamp
_COOLDOWNS: dict[str, float] = {}

PROVIDERS: dict[str, dict[str, Any]] = {
    "openverse": {
        "name": "Openverse (Free Photos + Audio · No Key)",
        "media_types": "photos_and_audio",
        "requires_key": False,
        "paused": False,
        "group": "Built-In (No API Key Required)",
        "key_url": "https://openverse.org/",
        "key_steps": [
            "No API key or account is needed — Openverse is built in and enabled by default.",
            "Searches only commercial-safe licenses (CC0, Public Domain, CC-BY) and logs attribution automatically.",
            "Click Test anytime to verify connectivity.",
        ],
        "free_limit": "Free · No key needed",
    },
    "wikimedia": {
        "name": "Wikimedia Commons (High-Res Photos · No Key)",
        "media_types": "photos_only",
        "requires_key": False,
        "paused": False,
        "group": "Built-In (No API Key Required)",
        "key_url": "https://commons.wikimedia.org/",
        "key_steps": [
            "No API key or account is needed — Wikimedia Commons is built in and enabled by default.",
            "Ideal for real-world industrial, engineering, product, science, and documentary photos.",
            "License and author attribution are saved automatically to stock_licenses.json.",
        ],
        "free_limit": "Free · No key needed",
    },
    "nasa": {
        "name": "NASA Library (Public Domain Videos · No Key)",
        "media_types": "photos_and_videos",
        "requires_key": False,
        "paused": False,
        "group": "Built-In (No API Key Required)",
        "key_url": "https://images.nasa.gov/",
        "key_steps": [
            "No API key or account is needed — NASA Image & Video Library is built in and enabled by default.",
            "Provides real public-domain HD .mp4 videos for science, space, earth, lab, energy & tech topics.",
            "Auto-activates when your script mentions space, engineering, science, earth, or aerospace.",
        ],
        "free_limit": "Free · Public Domain",
    },
    "coverr": {
        "name": "Coverr (Free HD/4K Stock Videos)",
        "media_types": "videos_only",
        "requires_key": True,
        "paused": False,
        "group": "Optional Free API Keys",
        "key_url": "https://coverr.co/developers",
        "key_steps": [
            "Open coverr.co/developers and create or sign in to a free Coverr account (no credit card).",
            "Create a new app inside the developer dashboard to generate your free API key.",
            "Copy the key, paste it here, and click Save & Connect. (Free tier asks for a 'Videos by Coverr' credit.)",
        ],
        "free_limit": "50 req/hr · free tier",
    },
    "unsplash": {
        "name": "Unsplash (Free High-Res Photos)",
        "media_types": "photos_only",
        "requires_key": True,
        "paused": False,
        "group": "Optional Free API Keys",
        "key_url": "https://unsplash.com/developers",
        "key_steps": [
            "Open unsplash.com/developers and sign in with a free Unsplash account.",
            "Click 'Your Apps' -> 'New Application', accept terms, and enter a short name.",
            "Copy the 'Access Key', paste it here, and click Save & Connect.",
        ],
        "free_limit": "50 req/hr · demo tier",
    },
    "pixabay": {
        "name": "Pixabay (Photos + Videos · Cached)",
        "media_types": "photos_and_videos",
        "requires_key": True,
        "paused": False,
        "group": "Legacy / Existing Key",
        "key_url": "https://pixabay.com/api/docs/",
        "key_steps": [
            "Note: Pixabay's website (pixabay.com/api/docs) currently returns HTTP 429 via Cloudflare on some networks/regions.",
            "If you already copied a Pixabay key, paste it here — Studio calls api directly with a 24h cache.",
            "Otherwise, skip Pixabay! You already have Coverr (1080p/4K videos), Unsplash, Openverse, Wikimedia & NASA.",
        ],
        "free_limit": "100 req/min · 24h cached",
    },
    "pexels": {
        "name": "Pexels (Paused for New Keys)",
        "media_types": "photos_and_videos",
        "requires_key": True,
        "paused": True,
        "group": "Legacy / Existing Key",
        "key_url": "https://www.pexels.com/api/",
        "key_steps": [
            "Pexels has currently PAUSED issuing new API keys ('New API key issuance is currently paused').",
            "If you already have an older Pexels API key, paste it here — existing keys still work (200 req/hr).",
            "Otherwise, use built-in Openverse / Wikimedia / NASA (no key) or Coverr (free video API).",
        ],
        "free_limit": "New keys paused · 200 req/hr existing",
    },
}

_NASA_KEYWORDS = {
    "space", "earth", "planet", "rocket", "launch", "orbit", "satellite", "nasa",
    "science", "lab", "laboratory", "energy", "solar", "sun", "moon", "mars",
    "climate", "atmosphere", "ocean", "aviation", "aircraft", "aerospace",
    "physics", "astronomy", "universe", "galaxy", "star", "robot", "rover",
    "telescope", "engineering", "technology", "satellite", "iss", "horizon",
}


def _default_cfg() -> dict[str, Any]:
    entries: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        # Zero-key providers are enabled by default out of the box.
        entries[pid] = {"enabled": not meta["requires_key"], "api_key": ""}
    return {"entries": entries}


def _mask_key(key: str) -> str:
    if not key:
        return ""
    return "*" * len(key) if len(key) <= 6 else f"{'*' * 8}{key[-4:]}"


def _cooldown_left(pid: str) -> int:
    return max(0, int(_COOLDOWNS.get(pid, 0.0) - time.time()))


def _set_cooldown(pid: str, seconds: int) -> None:
    _COOLDOWNS[pid] = time.time() + max(15, min(seconds, 1800))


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


def _is_active(pid: str, ent: dict[str, Any]) -> bool:
    meta = PROVIDERS[pid]
    if not ent.get("enabled"):
        return False
    if meta["requires_key"]:
        return bool(str(ent.get("api_key") or "").strip())
    return True


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    entries: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        ent = cfg["entries"].get(pid, {})
        raw_key = str(ent.get("api_key") or "")
        entries[pid] = {
            "enabled": bool(ent.get("enabled")),
            "has_key": bool(raw_key),
            "requires_key": bool(meta["requires_key"]),
            "paused": bool(meta.get("paused")),
            "group": meta.get("group", "Optional Free API Keys"),
            "api_key_masked": _mask_key(raw_key),
            "name": meta["name"],
            "media_types": meta["media_types"],
            "key_url": meta["key_url"],
            "key_steps": list(meta["key_steps"]),
            "free_limit": meta["free_limit"],
            "cooldown_sec": _cooldown_left(pid),
        }
    active = [p for p, e in entries.items() if e["enabled"] and (e["has_key"] or not e["requires_key"])]
    return {
        "active_providers": active,
        "active_count": len(active),
        "entries": entries,
        "storage": "clients/.ovs_stock_config.json (local only, gitignored)",
        "cache": "clients/.ovs_stock_cache/ (24h response cache)",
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
                if PROVIDERS[pid]["requires_key"]:
                    cur["enabled"] = False
            elif ent.get("api_key"):
                nk = str(ent["api_key"]).strip()
                if nk and not nk.startswith("****"):
                    cur["api_key"] = nk
                    cur["enabled"] = True
                    _COOLDOWNS.pop(pid, None)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def clear_key(provider_id: str) -> dict[str, Any]:
    cfg = load_config()
    if provider_id in cfg["entries"]:
        cfg["entries"][provider_id]["api_key"] = ""
        cfg["entries"][provider_id]["enabled"] = False
        _COOLDOWNS.pop(provider_id, None)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return get_public_config()


def _cache_path(pid: str, url: str) -> Path:
    digest = hashlib.sha256(f"{pid}:{url}".encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{pid}_{digest}.json"


def _http_get_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 12,
    *,
    cache_pid: str = "",
    use_cache: bool = True,
) -> dict[str, Any]:
    cpath = _cache_path(cache_pid or "generic", url) if use_cache else None
    if cpath and cpath.exists():
        try:
            age = time.time() - cpath.stat().st_mtime
            if age < CACHE_TTL_SEC:
                return json.loads(cpath.read_text(encoding="utf-8"))
        except Exception:
            pass

    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        if cache_pid and exc.code == 429:
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            try:
                wait_s = int(retry_after) if retry_after else 120
            except Exception:
                wait_s = 120
            _set_cooldown(cache_pid, wait_s)
        raise

    if cpath and isinstance(data, dict) and "error" not in data:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cpath.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass
    return data


def _quote_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((
        parts.scheme,
        parts.netloc,
        urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/:@"),
        parts.query,
        parts.fragment,
    ))


def _format_http_err(pid: str, exc: urllib.error.HTTPError) -> str:
    msg = exc.read().decode("utf-8", errors="ignore").strip()[:160]
    if exc.code == 429:
        return (
            f"HTTP 429 (Rate limit exceeded). {pid.title()} is throttling requests right now "
            "— Studio paused it briefly and will use built-in Openverse / Wikimedia / NASA automatically."
        )
    if exc.code == 401:
        return f"HTTP 401: Invalid API key for {pid.title()}. Check your key or use a built-in No-Key provider."
    if exc.code == 403 and pid == "pixabay":
        return "HTTP 403: Blocked by Pixabay/Cloudflare rate protection. Studio will fall back to No-Key providers."
    return f"HTTP {exc.code}: {msg or exc.reason}"


def test_provider(pid: str) -> dict[str, Any]:
    if pid not in PROVIDERS:
        return {"ok": False, "provider": pid, "error": "Unknown stock provider."}
    meta = PROVIDERS[pid]
    cfg = load_config()
    ent = cfg["entries"].get(pid, {})
    key = str(ent.get("api_key") or "").strip()
    if meta["requires_key"] and not key:
        if pid == "pexels":
            return {
                "ok": False,
                "provider": pid,
                "error": "Pexels paused new API key signups. Use built-in Openverse / Wikimedia / NASA (no key) or Coverr instead.",
            }
        return {"ok": False, "provider": pid, "error": "Missing API key — paste your key and click Save & Connect."}
    try:
        if pid == "openverse":
            data = _http_get_json(
                "https://api.openverse.org/v1/images/?q=nature&license_type=commercial&page_size=2",
                cache_pid=pid, use_cache=False,
            )
            ok = isinstance(data.get("results"), list)
        elif pid == "wikimedia":
            q = urllib.parse.urlencode({
                "action": "query", "format": "json", "meta": "siteinfo", "siprop": "general",
            })
            data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{q}", cache_pid=pid, use_cache=False)
            ok = isinstance((data.get("query") or {}).get("general"), dict)
            if not ok:
                err_info = (data.get("error") or {}).get("info") or "Wikimedia Commons search is temporarily busy."
                return {"ok": False, "provider": pid, "error": err_info}
        elif pid == "nasa":
            data = _http_get_json(
                "https://images-api.nasa.gov/search?q=earth&media_type=video&page_size=1",
                cache_pid=pid, use_cache=False,
            )
            ok = isinstance((data.get("collection") or {}).get("items"), list)
        elif pid == "coverr":
            data = _http_get_json(
                "https://api.coverr.co/videos?query=nature&page_size=1",
                headers={"Authorization": key}, cache_pid=pid, use_cache=False,
            )
            ok = isinstance(data.get("hits") or data.get("videos"), list)
        elif pid == "unsplash":
            data = _http_get_json(
                "https://api.unsplash.com/search/photos?query=nature&per_page=1",
                headers={"Authorization": f"Client-ID {key}"}, cache_pid=pid, use_cache=False,
            )
            ok = isinstance(data.get("results"), list)
        elif pid == "pixabay":
            q = urllib.parse.urlencode({"key": key, "q": "nature", "per_page": 3})
            data = _http_get_json(f"https://pixabay.com/api/?{q}", cache_pid=pid, use_cache=False)
            ok = isinstance(data.get("hits"), list)
        elif pid == "pexels":
            data = _http_get_json(
                "https://api.pexels.com/v1/search?query=nature&per_page=1",
                headers={"Authorization": key}, cache_pid=pid, use_cache=False,
            )
            ok = isinstance(data.get("photos"), list)
        else:
            return {"ok": False, "provider": pid, "error": "Unknown stock provider."}
        _COOLDOWNS.pop(pid, None)
        if not ok:
            return {"ok": False, "provider": pid, "error": f"{meta['name']} returned an unexpected response."}
        return {"ok": True, "provider": pid, "message": f"{meta['name']}: Connected!"}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "provider": pid, "error": _format_http_err(pid, exc)}
    except Exception as exc:
        return {"ok": False, "provider": pid, "error": str(exc)[:180]}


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


def _download_file(url: str, out_path: Path, timeout: int = 35, max_bytes: int = 45_000_000) -> bool:
    tmp = out_path.with_suffix(out_path.suffix + ".part")
    try:
        req = urllib.request.Request(_quote_url(url), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                return False
            total = 0
            with tmp.open("wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        tmp.unlink(missing_ok=True)
                        return False
                    fh.write(chunk)
        if tmp.exists() and tmp.stat().st_size > 2000:
            tmp.replace(out_path)
            return True
    except Exception:
        pass
    tmp.unlink(missing_ok=True)
    return False


def _is_valid_image_url(url: str) -> bool:
    low = url.lower().split("?", 1)[0]
    if any(low.endswith(bad) for bad in (".svg", ".gif", ".tif", ".tiff", ".pdf", ".bmp")):
        return False
    return True


def _query_matches_nasa(query: str) -> bool:
    words = set(re.findall(r"[a-z]+", query.lower()))
    return bool(words & _NASA_KEYWORDS)


def fetch_script_broll(
    query: str,
    dest_dir: Path,
    *,
    prefer_video: bool = True,
    orientation: str = "landscape",
) -> tuple[Path | None, str]:
    """Fetch & cache a single commercial-safe stock video or photo matching a spoken script topic."""
    clean_q = re.sub(r"[^a-zA-Z0-9\s]", " ", (query or "").strip())
    clean_q = re.sub(r"\s+", " ", clean_q).strip()[:40]
    if len(clean_q) < 3:
        return None, ""
    slug = re.sub(r"[^a-z0-9]+", "_", clean_q.lower()).strip("_")[:28]
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Reuse cached media file if already downloaded for this topic!
    for ext in (".mp4", ".jpg", ".png"):
        for hit in sorted(dest_dir.glob(f"stock_{slug}_*{ext}")):
            if hit.is_file() and hit.stat().st_size > 2000:
                return hit, f"cached stock ({hit.stem.split('_')[-1]})"

    cfg = load_config()
    # Priority: API-key video providers -> NASA video (if topic matches & prefer_video) -> API-key photo -> zero-key photos
    if prefer_video and _query_matches_nasa(clean_q):
        order = ["coverr", "pexels", "pixabay", "nasa", "unsplash", "wikimedia", "openverse"]
    else:
        order = ["coverr", "pexels", "pixabay", "unsplash", "wikimedia", "openverse", "nasa"]
    active = [p for p in order if _is_active(p, cfg["entries"].get(p, {}))]
    if not active:
        return None, ""

    for pid in active:
        if _cooldown_left(pid) > 0:
            continue
        if pid == "nasa" and not _query_matches_nasa(clean_q):
            continue
        key = str(cfg["entries"].get(pid, {}).get("api_key") or "").strip()
        try:
            # 1. Coverr (official free HD/4K video API — urls=true is required to receive 1080p mp4 links!)
            if pid == "coverr" and prefer_video:
                u = f"https://api.coverr.co/videos?{urllib.parse.urlencode({'query': clean_q, 'page_size': 5, 'urls': 'true'})}"
                data = _http_get_json(u, headers={"Authorization": key}, cache_pid=pid)
                hits = data.get("hits") or data.get("videos") or []
                want_vert = orientation == "portrait"
                hits = sorted(hits, key=lambda item: (0 if bool(item.get("is_vertical")) == want_vert else 1))
                for v in hits:
                    urls = v.get("urls") or {}
                    link = urls.get("mp4") or urls.get("mp4_download") or urls.get("mp4_preview") or v.get("video_url")
                    if link:
                        out = dest_dir / f"stock_{slug}_coverr.mp4"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {
                                "provider": "coverr", "query": clean_q,
                                "url": v.get("url") or f"https://coverr.co/videos/{v.get('id', '')}",
                                "author": "Coverr", "license": "Coverr Free License (credit recommended)",
                            })
                            return out, f"Coverr video: '{clean_q}'"

            # 2. Pexels (existing keys only — new signups paused)
            elif pid == "pexels":
                if prefer_video:
                    u = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode({'query': clean_q, 'per_page': 3, 'orientation': orientation})}"
                    data = _http_get_json(u, headers={"Authorization": key}, cache_pid=pid)
                    for v in (data.get("videos") or []):
                        files = [f for f in (v.get("video_files") or []) if f.get("file_type") == "video/mp4" and int(f.get("width") or 0) >= 640]
                        files.sort(key=lambda f: abs(int(f.get("width") or 0) - 1280))
                        if files and files[0].get("link"):
                            out = dest_dir / f"stock_{slug}_pexels.mp4"
                            if _download_file(files[0]["link"], out):
                                _record_license(dest_dir, out.name, {
                                    "provider": "pexels", "query": clean_q,
                                    "url": v.get("url", ""), "author": (v.get("user") or {}).get("name", ""),
                                    "license": "Pexels Free License",
                                })
                                return out, f"Pexels video: '{clean_q}'"
                u = f"https://api.pexels.com/v1/search?{urllib.parse.urlencode({'query': clean_q, 'per_page': 2, 'orientation': orientation})}"
                data = _http_get_json(u, headers={"Authorization": key}, cache_pid=pid)
                for p in (data.get("photos") or []):
                    link = (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("large")
                    if link:
                        out = dest_dir / f"stock_{slug}_pexels.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {
                                "provider": "pexels", "query": clean_q,
                                "url": p.get("url", ""), "author": p.get("photographer", ""),
                                "license": "Pexels Free License",
                            })
                            return out, f"Pexels photo: '{clean_q}'"

            # 3. Pixabay (24h cached + 429 cooldown)
            elif pid == "pixabay":
                if prefer_video:
                    u = f"https://pixabay.com/api/videos/?{urllib.parse.urlencode({'key': key, 'q': clean_q, 'per_page': 3, 'safesearch': 'true'})}"
                    data = _http_get_json(u, cache_pid=pid)
                    for v in (data.get("hits") or []):
                        vs = v.get("videos") or {}
                        link = (vs.get("medium") or vs.get("small") or {}).get("url")
                        if link:
                            out = dest_dir / f"stock_{slug}_pixabay.mp4"
                            if _download_file(link, out):
                                _record_license(dest_dir, out.name, {
                                    "provider": "pixabay", "query": clean_q,
                                    "url": v.get("pageURL", ""), "author": v.get("user", ""),
                                    "license": "Pixabay Content License",
                                })
                                return out, f"Pixabay video: '{clean_q}'"
                u = f"https://pixabay.com/api/?{urllib.parse.urlencode({'key': key, 'q': clean_q, 'image_type': 'photo', 'per_page': 3, 'safesearch': 'true'})}"
                data = _http_get_json(u, cache_pid=pid)
                for p in (data.get("hits") or []):
                    link = p.get("largeImageURL") or p.get("webformatURL")
                    if link:
                        out = dest_dir / f"stock_{slug}_pixabay.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {
                                "provider": "pixabay", "query": clean_q,
                                "url": p.get("pageURL", ""), "author": p.get("user", ""),
                                "license": "Pixabay Content License",
                            })
                            return out, f"Pixabay photo: '{clean_q}'"

            # 4. Unsplash (high-res photos)
            elif pid == "unsplash":
                u = f"https://api.unsplash.com/search/photos?{urllib.parse.urlencode({'query': clean_q, 'per_page': 2, 'orientation': orientation})}"
                data = _http_get_json(u, headers={"Authorization": f"Client-ID {key}"}, cache_pid=pid)
                for p in (data.get("results") or []):
                    link = (p.get("urls") or {}).get("regular") or (p.get("urls") or {}).get("full")
                    if link:
                        out = dest_dir / f"stock_{slug}_unsplash.jpg"
                        if _download_file(link, out):
                            _record_license(dest_dir, out.name, {
                                "provider": "unsplash", "query": clean_q,
                                "url": (p.get("links") or {}).get("html", ""),
                                "author": (p.get("user") or {}).get("name", ""),
                                "license": "Unsplash Free License",
                            })
                            return out, f"Unsplash photo: '{clean_q}'"

            # 5. Wikimedia Commons (built-in, ZERO key, commercial CC / Public Domain)
            elif pid == "wikimedia":
                wm_q = urllib.parse.urlencode({
                    "action": "query", "format": "json", "generator": "search",
                    "gsrsearch": f"{clean_q} filetype:bitmap", "gsrnamespace": "6", "gsrlimit": "6",
                    "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "1280",
                })
                data = _http_get_json(f"https://commons.wikimedia.org/w/api.php?{wm_q}", cache_pid=pid)
                pages = list(((data.get("query") or {}).get("pages") or {}).values())
                for pg in pages:
                    ii = (pg.get("imageinfo") or [{}])[0]
                    mime = str(ii.get("mime") or "")
                    if mime not in ("image/jpeg", "image/png"):
                        continue
                    w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
                    if w < 640 or h < 360:
                        continue
                    link = ii.get("thumburl") or ii.get("url")
                    if not link or not _is_valid_image_url(link):
                        continue
                    ext_meta = ii.get("extmetadata") or {}
                    lic = re.sub(r"<[^>]+>", "", str((ext_meta.get("LicenseShortName") or {}).get("value") or "CC")).strip()
                    author = re.sub(r"<[^>]+>", "", str((ext_meta.get("Artist") or {}).get("value") or "Wikimedia contributor")).strip()[:80]
                    ext = ".png" if mime == "image/png" else ".jpg"
                    out = dest_dir / f"stock_{slug}_wikimedia{ext}"
                    if _download_file(link, out):
                        _record_license(dest_dir, out.name, {
                            "provider": "wikimedia", "query": clean_q,
                            "url": ii.get("descriptionurl") or link,
                            "author": author, "license": lic,
                        })
                        return out, f"Wikimedia photo: '{clean_q}'"

            # 6. Openverse (built-in, ZERO key, commercial CC0 / PDM / CC-BY)
            elif pid == "openverse":
                ov_q = urllib.parse.urlencode({
                    "q": clean_q, "license_type": "commercial", "size": "large", "page_size": 6,
                })
                data = _http_get_json(f"https://api.openverse.org/v1/images/?{ov_q}", cache_pid=pid)
                for r in (data.get("results") or []):
                    link = str(r.get("url") or "")
                    w, h = int(r.get("width") or 0), int(r.get("height") or 0)
                    if not link or w < 640 or h < 360 or not _is_valid_image_url(link):
                        continue
                    ext = ".png" if link.lower().split("?", 1)[0].endswith(".png") else ".jpg"
                    out = dest_dir / f"stock_{slug}_openverse{ext}"
                    if _download_file(link, out):
                        _record_license(dest_dir, out.name, {
                            "provider": "openverse", "query": clean_q,
                            "url": r.get("foreign_landing_url") or link,
                            "author": str(r.get("creator") or "Openverse contributor")[:80],
                            "license": f"Openverse {str(r.get('license') or 'CC').upper()}",
                        })
                        return out, f"Openverse photo: '{clean_q}'"

            # 7. NASA Image & Video Library (built-in, ZERO key, public domain HD .mp4!)
            elif pid == "nasa":
                u = f"https://images-api.nasa.gov/search?{urllib.parse.urlencode({'q': clean_q, 'media_type': 'video', 'page_size': 2})}"
                data = _http_get_json(u, cache_pid=pid)
                for it in ((data.get("collection") or {}).get("items") or []):
                    col_href = it.get("href")
                    if not col_href:
                        continue
                    col = _http_get_json(_quote_url(col_href), cache_pid=pid)
                    if not isinstance(col, list):
                        continue
                    mp4s = [m for m in col if isinstance(m, str) and m.lower().endswith(".mp4")]
                    # Prefer lightweight preview/medium MP4s (~10-40 MB) instead of huge 500MB+ ~orig.mp4 masters
                    mp4s = [m for m in mp4s if "~orig" not in m.lower()] or mp4s
                    mp4s.sort(key=lambda s: (0 if "~medium" in s.lower() else (1 if "~small" in s.lower() else (2 if "~mobile" in s.lower() else 3))))
                    if mp4s:
                        meta0 = (it.get("data") or [{}])[0]
                        out = dest_dir / f"stock_{slug}_nasa.mp4"
                        if any(_download_file(cand, out) for cand in mp4s[:3]):
                            _record_license(dest_dir, out.name, {
                                "provider": "nasa", "query": clean_q,
                                "url": f"https://images.nasa.gov/details/{meta0.get('nasa_id', '')}",
                                "author": "NASA", "license": "Public Domain (NASA)",
                            })
                            return out, f"NASA video: '{clean_q}'"
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                _set_cooldown(pid, 120)
            continue
        except Exception:
            continue
    return None, ""


def fetch_stock_music(query: str, dest_dir: Path) -> tuple[Path | None, str]:
    """Optional zero-key commercial-safe ambient music via Openverse Audio (Freesound/Jamendo CC)."""
    clean_q = re.sub(r"[^a-zA-Z0-9\s]", " ", (query or "").strip())
    clean_q = re.sub(r"\s+", " ", clean_q).strip()[:40]
    if len(clean_q) < 3:
        return None, ""
    slug = re.sub(r"[^a-z0-9]+", "_", clean_q.lower()).strip("_")[:28]
    dest_dir.mkdir(parents=True, exist_ok=True)
    for hit in sorted(dest_dir.glob(f"stock_music_{slug}_*.mp3")):
        if hit.is_file() and hit.stat().st_size > 8000:
            return hit, "cached Openverse audio"
    try:
        ov_q = urllib.parse.urlencode({"q": clean_q, "license_type": "commercial", "page_size": 5})
        data = _http_get_json(f"https://api.openverse.org/v1/audio/?{ov_q}", cache_pid="openverse")
        for r in (data.get("results") or []):
            url = str(r.get("url") or "")
            dur = int(r.get("duration") or 0)
            if url.lower().split("?", 1)[0].endswith(".mp3") and 15000 <= dur <= 360000:
                out = dest_dir / f"stock_music_{slug}_openverse.mp3"
                if _download_file(url, out, timeout=40):
                    _record_license(dest_dir, out.name, {
                        "provider": "openverse_audio", "query": clean_q,
                        "url": r.get("foreign_landing_url") or url,
                        "author": str(r.get("creator") or "Openverse contributor")[:80],
                        "license": f"Openverse {str(r.get('license') or 'CC').upper()}",
                    })
                    return out, f"Openverse audio: '{clean_q}'"
    except Exception:
        pass
    return None, ""
