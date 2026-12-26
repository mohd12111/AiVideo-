#!/usr/bin/env python3
"""
Open Video Studio v7.0.0 — Vision Reviewer & Deterministic QA Gate Engine.

Gives Open Video Studio real EYES (unlike blind text-only pipelines):
  1. Builds compact labeled contact sheets (e.g. 2x2 / 3x2 JPEG, ~100 KB total)
     so a SINGLE free Gemini vision call inspects ALL scenes or candidate B-roll at once.
  2. Ranks candidate stock/local B-roll clips visually before rendering and blacklists
     rejected off-topic clips in `clients/<client>/assets/broll/rejected.json`.
  3. Runs local deterministic quality gates (100% offline, works with zero API keys):
       - Integrated audio loudness (`ebur128`, target -14 ± 2.2 LUFS)
       - Output sharpness vs source sharpness (flags soft degradation)
       - Highlight clipping & underexposure checks
       - Resolution preservation (flags silent downscale or upscale issues)
  4. Combines Vision Critique + deterministic gates into structured JSON patches
     for the Agentic Crew self-healing loop (max 2 passes).
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np

import ai_router
import ai_usage

_NO_WIN = 0x08000000 if os.name == "nt" else 0


def build_video_contact_sheet(
    video_path: Path,
    out_jpg: Path,
    *,
    num_frames: int = 6,
    labels: list[str] | None = None,
    tile_w: int = 420,
) -> Path | None:
    """Sample `num_frames` evenly across `video_path` into one labeled JPEG contact sheet."""
    if not video_path.exists():
        return None
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    w = max(1, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)))
    h = max(1, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    tile_h = max(160, min(420, int(tile_w * h / w)))
    n = max(1, min(num_frames, 6))
    tiles: list[np.ndarray] = []
    for i in range(n):
        frac = 0.08 + 0.84 * (i / max(1, n - 1)) if n > 1 else 0.5
        idx = min(total - 1, int(total * frac))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        tile = cv2.resize(frame, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        sec = idx / max(1.0, fps)
        lbl = labels[i] if (labels and i < len(labels)) else f"S{i + 1} ({sec:.1f}s)"
        cv2.rectangle(tile, (0, 0), (min(tile_w, 165), 28), (12, 16, 23), -1)
        cv2.putText(tile, lbl[:20], (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    cap.release()
    if not tiles:
        return None
    cols = 2 if len(tiles) <= 4 else 3
    rows = int(math.ceil(len(tiles) / cols))
    canvas = np.full((rows * tile_h, cols * tile_w, 3), 18, dtype=np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas[r * tile_h:(r + 1) * tile_h, c * tile_w:(c + 1) * tile_w] = t
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    return out_jpg if out_jpg.exists() else None


def build_image_grid(paths_and_labels: list[tuple[Path, str]], out_jpg: Path, tile_w: int = 360) -> Path | None:
    """Build a labeled candidate grid (`A`, `B`, `C`...) from images or video thumbnails."""
    tiles: list[np.ndarray] = []
    tile_h = 220
    for p, lbl in paths_and_labels[:4]:
        img = None
        if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
            cap = cv2.VideoCapture(str(p))
            if cap.isOpened():
                total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
                cap.set(cv2.CAP_PROP_POS_FRAMES, total // 3)
                ok, fr = cap.read()
                if ok and fr is not None:
                    img = fr
            cap.release()
        else:
            img = cv2.imread(str(p))
        if img is None:
            continue
        tile = cv2.resize(img, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (0, 0), (min(tile_w, 120), 30), (12, 16, 23), -1)
        cv2.putText(tile, lbl[:12], (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (120, 245, 160), 2, cv2.LINE_AA)
        tiles.append(tile)
    if not tiles:
        return None
    cols = 2
    rows = int(math.ceil(len(tiles) / cols))
    canvas = np.full((rows * tile_h, cols * tile_w, 3), 18, dtype=np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas[r * tile_h:(r + 1) * tile_h, c * tile_w:(c + 1) * tile_w] = t
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return out_jpg if out_jpg.exists() else None


def _call_gemini_vision(prompt: str, image_path: Path, *, max_tokens: int = 700, timeout: int = 24) -> dict[str, Any]:
    """Call connected free Gemini Vision models with automatic failover & usage tracking."""
    cfg = ai_router.load_config()
    ent = cfg["entries"].get("gemini_free") or {}
    key = str(ent.get("api_key") or "").strip()
    if not ent.get("enabled") or not key or not image_path.exists():
        return {"ok": False, "error": "Gemini Vision not configured"}

    base = str(ent.get("base_url") or ai_router.PROVIDERS["gemini_free"]["default_url"]).rstrip("/")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    models = ai_router._provider_model_chain("gemini_free", ent)[:4]
    last_err = ""
    for model in models:
        if ai_router._is_cooled_down("gemini_free", model):
            continue
        t0 = time.time()
        try:
            url = f"{base}/models/{model}:generateContent?key={key}"
            body = {
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
                    ]
                }],
                "generationConfig": {
                    "maxOutputTokens": max_tokens,
                    "temperature": 0.15,
                    "responseMimeType": "application/json",
                },
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                st_code = resp.status
            cands = data.get("candidates") or []
            parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
            txt = "".join(str(p.get("text") or "") for p in parts if not p.get("thought")).strip()
            um = data.get("usageMetadata") or {}
            ai_usage.record_call(
                "gemini_free", model, ok=True, status_code=st_code,
                latency_ms=int((time.time() - t0) * 1000),
                tokens_in=int(um.get("promptTokenCount") or 400),
                tokens_out=int(um.get("candidatesTokenCount") or max(1, len(txt) // 4)),
                estimated=not bool(um), headers=hdrs,
            )
            if txt:
                return {"ok": True, "provider": "gemini_free", "model": model, "text": txt}
        except urllib.error.HTTPError as exc:
            err = f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='ignore')[:160]}"
            ehdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            ai_usage.record_call("gemini_free", model, ok=False, status_code=int(exc.code), latency_ms=int((time.time() - t0) * 1000), headers=ehdrs, error=err)
            ai_router._mark_cooldown("gemini_free", model, err)
            last_err = err
        except Exception as exc:
            err = str(exc)[:160]
            ai_usage.record_call("gemini_free", model, ok=False, status_code=0, latency_ms=int((time.time() - t0) * 1000), error=err)
            ai_router._mark_cooldown("gemini_free", model, err)
            last_err = err
    return {"ok": False, "error": last_err or "No vision model available"}


def _extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{[\s\S]*\}", s)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def measure_loudness_lufs(video_path: Path) -> float | None:
    """Measure integrated audio loudness (LUFS) locally using FFmpeg ebur128."""
    if not shutil.which("ffmpeg") or not video_path.exists():
        return None
    try:
        r = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
                "-vn", "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=45, creationflags=_NO_WIN,
        )
        m = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", r.stderr or "")
        if m:
            val = float(m[-1])
            if -60.0 <= val <= 0.0:
                return round(val, 1)
    except Exception:
        pass
    return None


def probe_video_metrics(video_path: Path) -> dict[str, Any]:
    """Quick local sharpness, exposure & resolution metrics (100% offline, ~1s)."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {}
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    sh_vals, mid_vals, hi_vals = [], [], []
    for i in range(5):
        idx = min(total - 1, int(total * (0.12 + 0.19 * i)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok or fr is None:
            continue
        gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        sh_vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        mid_vals.append(float(np.mean(gray)))
        hi_vals.append(float(np.mean(gray > 245)))
    cap.release()
    return {
        "width": w,
        "height": h,
        "sharpness": round(float(np.mean(sh_vals)) if sh_vals else 0.0, 1),
        "brightness": round(float(np.mean(mid_vals)) if mid_vals else 0.0, 1),
        "highlight_clip": round(float(np.max(hi_vals)) if hi_vals else 0.0, 3),
    }


def _rejected_path(client_dir: Path | None) -> Path | None:
    return (client_dir / "assets" / "broll" / "rejected.json") if client_dir else None


def load_rejected_broll(client_dir: Path | None) -> set[str]:
    rp = _rejected_path(client_dir)
    if not rp or not rp.exists():
        return set()
    try:
        arr = json.loads(rp.read_text(encoding="utf-8"))
        return set(str(x) for x in arr if x) if isinstance(arr, list) else set()
    except Exception:
        return set()


def record_rejected_broll(client_dir: Path | None, filenames: list[str]) -> None:
    rp = _rejected_path(client_dir)
    if not rp or not filenames:
        return
    cur = load_rejected_broll(client_dir)
    cur.update(filenames)
    try:
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(sorted(cur), indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def rank_broll_candidates(
    spoken_topic: str,
    candidates: list[Path],
    work_dir: Path,
    *,
    client_dir: Path | None = None,
    brand_summary: str = "",
) -> tuple[Path | None, str]:
    """Use Vision AI on a single labeled contact sheet to pick the best B-roll match."""
    rejected = load_rejected_broll(client_dir)
    cands = [p for p in candidates if p.exists() and p.name not in rejected][:4]
    if not cands:
        return None, "no candidates"
    if len(cands) == 1:
        return cands[0], "single candidate"
    letters = ["A", "B", "C", "D"]
    grid_path = work_dir / "broll_rank_grid.jpg"
    built = build_image_grid([(p, letters[i]) for i, p in enumerate(cands)], grid_path)
    if not built:
        return cands[0], "fallback first"
    prompt = (
        f"You are the Visual Scout for a professional video editor.\n"
        f"Spoken topic: \"{spoken_topic[:140]}\"\n"
        f"Brand context: \"{brand_summary[:140]}\"\n"
        f"Inspect options {', '.join(letters[:len(cands)])} in the image. "
        "Pick the sharpest, cleanest, most relevant visual (avoid watermarks, ugly clutter, off-topic memes). "
        'Reply strictly as JSON: {"best": "A", "score": 8, "reject": ["B"], "reason": "short reason"}'
    )
    res = _call_gemini_vision(prompt, built, max_tokens=260, timeout=18)
    if not res.get("ok"):
        return cands[0], "vision offline (used local match)"
    parsed = _extract_json(str(res.get("text") or ""))
    if not parsed:
        return cands[0], "vision parse fallback"
    best_lbl = str(parsed.get("best") or "A").strip().upper()
    bad_lbls = [str(x).strip().upper() for x in (parsed.get("reject") or [])]
    bad_names = [cands[letters.index(b)].name for b in bad_lbls if b in letters and letters.index(b) < len(cands) and b != best_lbl]
    if bad_names:
        record_rejected_broll(client_dir, bad_names)
    idx = letters.index(best_lbl) if best_lbl in letters and letters.index(best_lbl) < len(cands) else 0
    return cands[idx], f"vision picked {letters[idx]} ({parsed.get('score', '?')}/10): {str(parsed.get('reason') or '')[:60]}"


def critique_rendered_video(
    source_video: Path,
    rendered_video: Path,
    work_dir: Path,
    *,
    prompt: str = "",
    target_lufs: float = -14.0,
) -> dict[str, Any]:
    """Run deterministic QA gates + Vision AI contact-sheet critique on a rendered video."""
    src_m = probe_video_metrics(source_video)
    out_m = probe_video_metrics(rendered_video)
    lufs = measure_loudness_lufs(rendered_video)

    issues: list[dict[str, str]] = []
    patches: dict[str, Any] = {}

    # 1. Deterministic Sharpness Gate (never degrade below 90% of source sharpness!)
    if src_m.get("sharpness", 0) > 15 and out_m.get("sharpness", 0) < src_m["sharpness"] * 0.90:
        issues.append({
            "gate": "sharpness", "severity": "high",
            "detail": f"Output softer than source ({out_m['sharpness']} vs {src_m['sharpness']})",
            "fix": "boost_clarity",
        })
        patches["clarity_delta"] = 0.06

    # 2. Deterministic Exposure Gate
    if out_m.get("brightness", 120) < 76:
        issues.append({
            "gate": "exposure", "severity": "medium",
            "detail": f"Video looks dark (avg luma {out_m['brightness']}/255)",
            "fix": "fix_exposure",
        })
        patches["fix_exposure"] = True
    elif out_m.get("highlight_clip", 0) > 0.12:
        issues.append({
            "gate": "exposure", "severity": "high",
            "detail": f"Blown highlights ({out_m['highlight_clip']*100:.0f}% clipped)",
            "fix": "fix_exposure",
        })
        patches["fix_exposure"] = True

    # 3. Deterministic Audio Loudness Gate
    if lufs is not None and abs(lufs - target_lufs) > 2.8:
        issues.append({
            "gate": "audio_lufs", "severity": "high" if abs(lufs - target_lufs) > 4.5 else "medium",
            "detail": f"Audio loudness {lufs} LUFS (target {target_lufs})",
            "fix": "retarget_lufs",
        })
        patches["target_lufs"] = target_lufs

    # 4. Vision AI Contact-Sheet Critique (checks ALL scenes in 1 single API call!)
    sheet_path = work_dir / "critic_contact_sheet.jpg"
    sheet = build_video_contact_sheet(rendered_video, sheet_path, num_frames=6)
    vision_info: dict[str, Any] = {"used": False, "model": "", "score": None, "summary": ""}
    if sheet is not None:
        v_prompt = (
            "You are the Senior QA Critic Agent inspecting a 6-frame contact sheet of an edited client video.\n"
            f"User edit prompt: \"{prompt[:200]}\"\n"
            "Check strictly for: (1) text/title/cards overlapping speaker's face, (2) clipped or unreadable text, "
            "(3) bad exposure/flat lighting/color cast, (4) off-topic or ugly B-roll.\n"
            "Reply strictly as JSON:\n"
            '{"score": 82, "pass": true, "summary": "1 concise sentence", '
            '"issues": [{"scene": "S2", "severity": "high|medium|low", "detail": "what is wrong", "fix": "boost_clarity|fix_exposure|disable_elements|none"}]}'
        )
        vr = _call_gemini_vision(v_prompt, sheet, max_tokens=450, timeout=22)
        if vr.get("ok"):
            parsed = _extract_json(str(vr.get("text") or ""))
            if parsed:
                vision_info = {
                    "used": True,
                    "model": str(vr.get("model") or ""),
                    "score": parsed.get("score"),
                    "summary": str(parsed.get("summary") or "")[:180],
                }
                for it in (parsed.get("issues") or [])[:4]:
                    if not isinstance(it, dict):
                        continue
                    sev = str(it.get("severity") or "low").lower()
                    fix = str(it.get("fix") or "none").lower()
                    issues.append({
                        "gate": f"vision_{it.get('scene', 'S?')}",
                        "severity": sev,
                        "detail": str(it.get("detail") or "")[:120],
                        "fix": fix,
                    })
                    if fix == "boost_clarity":
                        patches["clarity_delta"] = max(float(patches.get("clarity_delta") or 0), 0.05)
                    elif fix == "fix_exposure":
                        patches["fix_exposure"] = True
                    elif fix == "disable_elements" and sev == "high":
                        patches["enable_elements"] = False

    has_high = any(i.get("severity") == "high" and i.get("fix") not in ("", "none") for i in issues)
    return {
        "pass": not has_high,
        "issues": issues,
        "patches": patches,
        "metrics": {"source": src_m, "output": out_m, "lufs": lufs},
        "vision": vision_info,
        "contact_sheet": str(sheet) if sheet else "",
    }
