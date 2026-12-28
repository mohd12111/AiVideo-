#!/usr/bin/env python3
"""
Multi-Scene Creative Edit Engine for Open Video Studio v6.5 (100% local, zero AI tokens).
Transforms raw or continuous talking-head videos into richly edited, prompt-driven cuts:
  1. Prompt-First Creative Parser (prompt always overrides brand style defaults!)
  2. Real Multi-Scene Detection (PySceneDetect / OpenCV HSV cuts, silence beats, pacing beats)
  3. Per-Scene Framing & Color Rhythm (alternating face-safe zoom, exposure fix, LUT, CAS clarity, grain=0)
  4. Real Animated Transitions (dissolve, luma_fade, whip_left, whip_right, zoom_in, film_burn, hard_cut)
  5. Real Client Images & B-Roll Cutaways (keyword-matched from client raw uploads / assets/broll / assets/images,
     rendered as crisp rounded floating cards with subtle Ken Burns motion & smooth fades)
  6. Real Animated Graphic Elements (Pillow anti-aliased hook title card, scene chapter pills, subtle brand logo bug,
     and animated top progress bar — zero external browser needed!)
  7. Real Background Music + Foley SFX + Voice Auto-Ducking (reuses sfx_mixer.py + assets/audio/{music,sfx}/)
  8. Real Animated Captions (cached faster-whisper transcription + captions_builder.py modern .ass burn-in)
  9. Full Scenes Manifest & Change Summary (exact layers applied saved to scenes_manifest.json!)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
MUSIC_DIR = ROOT / "assets" / "audio" / "music"
SFX_DIR = ROOT / "assets" / "audio" / "sfx"
LUTS_DIR = ROOT / "assets" / "luts"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
_NO_WIN = 0x08000000 if os.name == "nt" else 0

XFADE_TRANSITIONS = {
    "hard_cut": "",
    "crisp_hard_cut": "",
    "cut": "",
    "dissolve": "fade",
    "smooth_dissolve": "fade",
    "crossfade": "fade",
    "luma_fade": "fadeblack",
    "film_burn": "fadewhite",
    "whip_left": "smoothleft",
    "whip_right": "smoothright",
    "whip_up": "smoothup",
    "whip_down": "smoothdown",
    "zoom_in": "zoomin",
    "slide_left": "slideleft",
    "slide_right": "slideright",
    "circle_open": "circleopen",
    "radial_wipe": "radial",
    "diag_wipe": "diagtl",
    "squeeze_h": "squeezeh",
    "pixelize": "pixelize",
    "hl_wind": "hlwind",
}

ROLE_NAMES = [
    "Hook",
    "Setup",
    "Key Point 1",
    "Key Point 2",
    "Key Point 3",
    "Deep Dive",
    "Highlight",
    "Proof / Demo",
    "Insight",
    "Recap",
    "Takeaway",
    "Closing / CTA",
]

STOP_TOKENS = {
    "the", "and", "for", "with", "that", "this", "from", "make", "look", "like", "video",
    "edit", "clean", "more", "better", "score", "add", "use", "give", "into", "very",
    "good", "best", "nice", "new", "all", "some", "your", "our", "have", "will", "can",
    "style", "music", "transition", "transitions", "scene", "scenes", "image", "images",
    "element", "elements", "animation", "animations", "animated", "caption", "captions",
    "subtitle", "subtitles", "title", "titles", "voice", "audio", "clear", "crisp",
}


def _esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def _hex_to_rgb(hx: str, default: tuple[int, int, int] = (245, 201, 106)) -> tuple[int, int, int]:
    h = (hx or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except ValueError:
            pass
    return default


def _load_font(size: int, bold: bool = True) -> Any:
    from PIL import ImageFont
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _probe_video(path: Path) -> dict[str, Any]:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True, creationflags=_NO_WIN)
    d = json.loads(r.stdout or "{}")
    vs = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    aus = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps_raw = str(vs.get("r_frame_rate") or "30/1")
    if "/" in fps_raw:
        num, den = fps_raw.split("/", 1)
        fps = float(num) / max(1.0, float(den or 1.0))
    else:
        fps = float(fps_raw or 30.0)
    return {
        "width": int(vs.get("width") or 1920),
        "height": int(vs.get("height") or 1080),
        "fps": round(fps, 3) if fps > 0 else 30.0,
        "duration": max(0.1, float((d.get("format") or {}).get("duration") or 0.1)),
        "has_audio": aus is not None,
    }


def _prompt_tokens(prompt: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z]{3,}", (prompt or "").lower()) if t not in STOP_TOKENS}


def parse_prompt_directives(
    prompt: str,
    *,
    requested_tx: str = "auto",
    requested_music: str = "auto",
    requested_lut: str = "",
) -> dict[str, Any]:
    """Translate user prompt directly into concrete creative directives (prompt overrides defaults!)."""
    pl = (prompt or "").lower()
    out: dict[str, Any] = {
        "transition_mode": requested_tx or "auto",
        "music_mode": requested_music or "auto",
        "lut_override": requested_lut or "",
        "want_music": True,
        "want_broll": True,
        "want_elements": True,
        "want_sfx": True,
        "want_captions": True,
        "want_progress_bar": True,
        "keywords": sorted(_prompt_tokens(prompt)),
        "overrides": [],
    }

    # Explicit negative overrides from prompt
    if any(p in pl for p in ("no music", "without music", "mute music", "remove music")):
        out["want_music"] = False
        out["music_mode"] = "none"
        out["overrides"].append("music=off")
    if any(p in pl for p in ("no sfx", "without sfx", "no sound effect")):
        out["want_sfx"] = False
        out["overrides"].append("sfx=off")
    if any(p in pl for p in ("no caption", "without caption", "no subtitle", "remove caption")):
        out["want_captions"] = False
        out["overrides"].append("captions=off")
    if any(p in pl for p in ("no element", "no title", "no overlay", "clean screen")):
        out["want_elements"] = False
        out["overrides"].append("elements=off")
    if any(p in pl for p in ("no image", "no b-roll", "no broll", "speaker only")):
        out["want_broll"] = False
        out["overrides"].append("broll=off")
    if "no progress" in pl:
        out["want_progress_bar"] = False

    # Transition overrides from prompt (only if user left dropdown on auto)
    if out["transition_mode"] in ("auto", "auto_cinema"):
        if any(p in pl for p in ("hard cut", "no transition", "jump cut")):
            out["transition_mode"] = "hard_cut"
            out["overrides"].append("transition=hard_cut")
        elif any(p in pl for p in ("whip up", "swipe up")):
            out["transition_mode"] = "whip_up"
            out["overrides"].append("transition=whip_up")
        elif any(p in pl for p in ("whip down", "swipe down")):
            out["transition_mode"] = "whip_down"
            out["overrides"].append("transition=whip_down")
        elif any(p in pl for p in ("whip right", "swipe right")):
            out["transition_mode"] = "whip_right"
            out["overrides"].append("transition=whip_right")
        elif any(p in pl for p in ("whip", "swipe", "slide")):
            out["transition_mode"] = "whip_left"
            out["overrides"].append("transition=whip_left")
        elif any(p in pl for p in ("circle open", "iris")):
            out["transition_mode"] = "circle_open"
            out["overrides"].append("transition=circle_open")
        elif any(p in pl for p in ("radial", "clock wipe")):
            out["transition_mode"] = "radial_wipe"
            out["overrides"].append("transition=radial_wipe")
        elif any(p in pl for p in ("glitch", "pixelize", "pixel")):
            out["transition_mode"] = "pixelize"
            out["overrides"].append("transition=pixelize")
        elif any(p in pl for p in ("squeeze",)):
            out["transition_mode"] = "squeeze_h"
            out["overrides"].append("transition=squeeze_h")
        elif any(p in pl for p in ("wind", "streak")):
            out["transition_mode"] = "hl_wind"
            out["overrides"].append("transition=hl_wind")
        elif any(p in pl for p in ("diagonal",)):
            out["transition_mode"] = "diag_wipe"
            out["overrides"].append("transition=diag_wipe")
        elif any(p in pl for p in ("varied transition", "multiple transition", "different transition", "dynamic transition", "multi-mix", "mixed transition", "auto cinema", "auto transition")):
            out["transition_mode"] = "auto_cinema"
        elif any(p in pl for p in ("zoom transition", "zoom in transition", "zoom punch transition", "whip zoom")):
            out["transition_mode"] = "zoom_in"
            out["overrides"].append("transition=zoom_in")
        elif any(p in pl for p in ("luma", "fade black", "dip to black", "netflix", "documentary", "moody")):
            out["transition_mode"] = "luma_fade"
            out["overrides"].append("transition=luma_fade")
        elif any(p in pl for p in ("film burn", "flash", "white fade", "wedding")):
            out["transition_mode"] = "film_burn"
            out["overrides"].append("transition=film_burn")
        elif any(p in pl for p in ("dissolve", "crossfade", "smooth transition", "soft fade")):
            out["transition_mode"] = "dissolve"
            out["overrides"].append("transition=dissolve")
        else:
            out["transition_mode"] = "auto_cinema"

    # LUT mood override from prompt (takes precedence over generic preset!)
    lut_rules = [
        (("dark", "moody", "netflix", "documentary", "doc", "contrast"), "high_contrast_doc.cube"),
        (("teal", "orange", "hollywood", "movie", "blockbuster", "trailer"), "teal_orange_cinema.cube"),
        (("warm", "gold", "golden", "luxury", "premium", "honey"), "golden_product.cube"),
        (("kodak", "vintage", "retro", "wedding", "film print"), "kodak_warm_print.cube"),
        (("cool", "industrial", "factory", "machine", "steel", "tech", "blue"), "cool_industrial.cube"),
        (("bleach", "gritty", "harsh", "raw look"), "bleach_bypass.cube"),
        (("apple", "minimal", "neutral", "natural color", "true color"), "neutral_film_balance.cube"),
        (("commercial", "bright", "vibrant", "ad look", "pop"), "warm_commercial.cube"),
    ]
    for kws, lut_name in lut_rules:
        if any(k in pl for k in kws) and (LUTS_DIR / lut_name).exists():
            out["lut_override"] = lut_name
            out["overrides"].append(f"lut={lut_name}")
            break

    # Pacing override from prompt
    if any(k in pl for k in ("fast", "reel", "short", "tiktok", "viral", "energetic", "high energy", "punchy")):
        out["pacing_override"] = "fast"
    elif any(k in pl for k in ("calm", "slow", "netflix", "documentary", "relaxed", "wedding")):
        out["pacing_override"] = "calm"
    else:
        out["pacing_override"] = ""

    return out


def _pick_music_track(music_mode: str, prompt: str, client_dir: Path | None) -> Path | None:
    if (music_mode or "").lower() in ("none", "off", "false", "0"):
        return None
    # Explicit relative path or filename
    if music_mode and music_mode.lower() not in ("auto", ""):
        cand = (ROOT / music_mode).resolve()
        if cand.exists() and cand.is_file():
            return cand
        for d in ([client_dir / "assets" / "audio" / "music"] if client_dir else []) + [MUSIC_DIR]:
            if d.exists():
                c2 = d / Path(music_mode).name
                if c2.exists():
                    return c2

    # Pool client tracks + global CC0 tracks
    tracks: list[Path] = []
    if client_dir:
        cm = client_dir / "assets" / "audio" / "music"
        if cm.exists():
            tracks += sorted(p for p in cm.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
    if MUSIC_DIR.exists():
        tracks += sorted(p for p in MUSIC_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
    if not tracks:
        return None
    pl = (prompt or "").lower()
    # 1. Exact stem token match first (e.g. "curiosity" -> curiosity_doc.mp3)
    for tok in re.findall(r"[a-zA-Z]{4,}", pl):
        if tok in ("music", "background", "track", "audio", "song", "sound"):
            continue
        hit = next((t for t in tracks if tok in t.stem.lower()), None)
        if hit:
            return hit
    # 2. Mood keyword match fallback
    if any(k in pl for k in ("doc", "netflix", "explain", "tech", "industrial", "curio", "learn")):
        hit = next((t for t in tracks if "curios" in t.stem.lower() or "doc" in t.stem.lower()), None)
        if hit:
            return hit
    if any(k in pl for k in ("warm", "chill", "lounge", "luxury", "hazy", "after", "calm")):
        hit = next((t for t in tracks if "hazy" in t.stem.lower() or "warm" in t.stem.lower() or "ambient" in t.stem.lower()), None)
        if hit:
            return hit
    return tracks[0]


def _pick_sfx(tx_name: str, is_hook: bool = False) -> Path | None:
    if not SFX_DIR.exists():
        return None
    if is_hook:
        cands = ["sub_hit_soft.mp3", "riser_soft.mp3", "whoosh_soft_pop.mp3"]
    elif tx_name in ("whip_left", "whip_right", "slide_left"):
        cands = ["whoosh_cinematic.mp3", "whoosh_air.mp3"]
    elif tx_name == "zoom_in":
        cands = ["riser_soft.mp3", "sweep_soft.mp3", "whoosh_air.mp3"]
    elif tx_name == "luma_fade":
        cands = ["sweep_soft.mp3", "sub_hit_soft.mp3"]
    elif tx_name == "film_burn":
        cands = ["click_shutter.mp3", "whoosh_soft_pop.mp3"]
    else:
        cands = ["whoosh_soft_pop.mp3", "whoosh_air.mp3"]
    for nm in cands:
        p = SFX_DIR / nm
        if p.exists():
            return p
    all_sfx = sorted(p for p in SFX_DIR.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
    return all_sfx[0] if all_sfx else None


SYNONYMS: dict[str, set[str]] = {
    "washer": {"washing", "machine", "laundry", "drum", "appliance"},
    "washing": {"washer", "laundry", "machine"},
    "car": {"vehicle", "auto", "automobile", "wheel", "driving", "road", "hub"},
    "wheel": {"car", "hub", "vehicle", "tire", "tyre", "driving"},
    "motor": {"engine", "rotor", "electric", "machine"},
    "factory": {"industrial", "plant", "manufacturing", "workshop"},
    "tea": {"chai", "cup", "leaf", "leaves", "brew", "drink"},
    "coffee": {"brew", "cup", "bean", "beans", "espresso"},
    "phone": {"mobile", "smartphone", "app", "screen"},
    "food": {"kitchen", "recipe", "cook", "dish", "meal"},
}

GENERIC_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has", "had",
    "you", "your", "our", "they", "them", "their", "its", "can", "will", "would", "could", "should",
    "but", "not", "all", "into", "about", "what", "which", "when", "where", "who", "why", "how",
    "welcome", "episode", "today", "know", "different", "generally", "mainly", "other", "hand",
    "between", "next", "explain", "more", "very", "also", "just", "there", "here", "does", "did",
    "use", "used", "using", "lets", "let", "understand", "difference", "matter", "types", "type",
}


def _detect_top_edge_badge(video_path: Path, sample_sec: float = 1.5) -> bool:
    """Detect if raw footage already has a burned-in bright badge/logo in the top 7.5% band."""
    try:
        import cv2
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(sample_sec * fps)))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return False
        h, w = frame.shape[:2]
        band = frame[0 : max(8, int(h * 0.075)), int(w * 0.15) : int(w * 0.85)]
        gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 80, 180)
        return float((gray > 225).mean()) > 0.22 and float((edges > 0).mean()) > 0.025
    except Exception:
        return False


def fix_transcript_brand_spelling(segs: list[dict[str, Any]], brand_name: str = "", glossary: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """
    Universal homophone/fuzzy brand-name spelling corrector for Whisper output.
    Prevents brand names like 'Acme Impex' from becoming 'Acme Impacts' in captions!
    Uses tight 0.78 standalone similarity, or 0.58 when immediately adjacent to another brand token.
    """
    if not segs or (not brand_name and not glossary):
        return segs
    from difflib import SequenceMatcher
    repl_map: dict[str, str] = {}
    if glossary:
        for k, v in glossary.items():
            if k and v:
                repl_map[str(k).strip().lower()] = str(v).strip()

    brand_tokens = [t for t in re.findall(r"[A-Za-z0-9]+", brand_name or "") if len(t) >= 2]
    brand_lower = {t.lower(): t for t in brand_tokens if len(t) >= 4}
    brand_ctx = {t.lower() for t in brand_tokens}

    def _phon(s: str) -> str:
        s = re.sub(r"cts\b|kts\b|ks\b|cs\b", "x", s)
        s = s.replace("ph", "f").replace("ck", "k").replace("qu", "k")
        return s

    def _fix_word(raw: str, prev_core: str) -> tuple[str, str]:
        m = re.match(r"^(\s*)([A-Za-z0-9'-]+)(.*)$", raw)
        if not m:
            return raw, ""
        lead, core, trail = m.groups()
        cl = core.lower()
        if cl in repl_map:
            out_core = repl_map[cl]
            return f"{lead}{out_core}{trail}", out_core.lower()
        near_brand = prev_core in brand_ctx
        thresh = 0.72 if near_brand else 0.82
        if len(cl) >= 4 and (near_brand or (cl not in STOP_TOKENS and cl not in GENERIC_WORDS)):
            pcl = _phon(cl)
            for bl, canonical in brand_lower.items():
                if cl != bl and cl[0] == bl[0]:
                    sim = max(
                        SequenceMatcher(None, cl, bl).ratio(),
                        SequenceMatcher(None, pcl, _phon(bl)).ratio(),
                    )
                    if sim >= thresh:
                        return f"{lead}{canonical}{trail}", bl
        return raw, cl

    fixed: list[dict[str, Any]] = []
    for seg in segs:
        s_copy = dict(seg)
        words = seg.get("words") or []
        prev = ""
        if words:
            nw = []
            for wd in words:
                wc = dict(wd)
                new_w, prev = _fix_word(str(wd.get("word") or ""), prev)
                wc["word"] = new_w
                nw.append(wc)
            s_copy["words"] = nw
            s_copy["text"] = " ".join(str(x["word"]).strip() for x in nw).strip()
        else:
            out_toks = []
            for tok in str(seg.get("text") or "").split():
                nt, prev = _fix_word(tok, prev)
                out_toks.append(nt)
            s_copy["text"] = " ".join(out_toks)
        fixed.append(s_copy)
    return fixed


def _load_or_transcribe_script(
    src: Path,
    analysis_dir: Path | None,
    work_dir: Path,
    *,
    progress_cb: Callable[[int, str], None] | None = None,
    initial_prompt: str = "",
) -> tuple[list[dict[str, Any]], Path | None]:
    """Step 1 FIRST: read existing episode transcript.json or transcribe with local Whisper (cached)."""
    # 1. Prefer curated/clean episode transcript.json if present (e.g. from Whisper small!)
    if analysis_dir and (analysis_dir / "transcript.json").exists():
        try:
            data = json.loads((analysis_dir / "transcript.json").read_text(encoding="utf-8-sig"))
            segs = data.get("segments") or []
            if segs:
                return segs, (analysis_dir / "transcript.json")
        except Exception:
            pass

    # 2. Check cached auto_captions transcript keyed by source file
    sig = hashlib.sha1(f"{src.resolve()}|{src.stat().st_size}|{src.stat().st_mtime_ns}".encode("utf-8")).hexdigest()[:12]
    cache_dir = (analysis_dir or work_dir) / "auto_captions"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tr_json = cache_dir / f"transcript_{sig}.json"
    if tr_json.exists():
        try:
            data = json.loads(tr_json.read_text(encoding="utf-8-sig"))
            segs = data.get("segments") or []
            if segs:
                return segs, tr_json
        except Exception:
            pass

    # 3. Run local faster-whisper transcription FIRST (100% free & offline)
    try:
        import faster_whisper  # noqa: F401
        if progress_cb:
            progress_cb(8, "[1/5] Transcribing video script first (local Whisper)...")
        sys.path.insert(0, str(SRC / "audio"))
        from local_transcribe import decode_audio_ffmpeg
        from faster_whisper import WhisperModel
        audio = decode_audio_ffmpeg(src, 16000)
        model = WhisperModel("base", device="cpu", compute_type="int8")
        wh_kwargs: dict[str, Any] = {"word_timestamps": True, "vad_filter": True}
        if initial_prompt and initial_prompt.strip():
            wh_kwargs["initial_prompt"] = initial_prompt.strip()[:220]
        segs_raw, _ = model.transcribe(audio, **wh_kwargs)
        segs = []
        for seg in segs_raw:
            words = [{"word": wd.word, "start": round(wd.start, 2), "end": round(wd.end, 2)} for wd in (seg.words or [])]
            txt = seg.text.strip()
            if txt:
                segs.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": txt, "words": words})
        if segs:
            tr_json.write_text(json.dumps({"segments": segs}, indent=2), encoding="utf-8")
            return segs, tr_json
    except Exception:
        pass
    return [], None


def _text_words_expanded(text: str) -> set[str]:
    base = {w for w in re.findall(r"[a-zA-Z]{3,}", (text or "").lower()) if w not in GENERIC_WORDS}
    exp = set(base)
    for w in base:
        for syn in SYNONYMS.get(w, ()):
            exp.add(syn)
    return exp


def _file_topic_words(p: Path) -> set[str]:
    clean = re.sub(r"^(real|broll|clip|img|photo|stock|candidate)[_\-\s]+", "", p.stem.lower())
    return {w for w in re.findall(r"[a-zA-Z]{3,}", clean) if w not in {"mp4", "jpg", "jpeg", "png", "webp", "mov", "hd", "fhd", "uhd", "driving", "video"}}


def _match_broll_for_script(scene_text: str, candidates: list[Path], already_used: set[Path], min_score: int = 1) -> tuple[Path | None, str]:
    """Strictly match a B-roll/image file ONLY when its filename matches words actually spoken in this scene."""
    if not scene_text or not candidates:
        return None, ""
    spoken = _text_words_expanded(scene_text)
    if not spoken:
        return None, ""
    best: tuple[int, Path | None, str] = (0, None, "")
    for p in candidates:
        if p in already_used:
            continue
        f_words = _file_topic_words(p)
        hits = sorted(f_words & spoken)
        if not hits:
            # Also check substring match (e.g. "washer" in "washing")
            for fw in f_words:
                if any(fw in sw or sw in fw for sw in spoken if len(sw) >= 4 and len(fw) >= 4):
                    hits.append(fw)
        score = len(set(hits))
        if score >= min_score and score > best[0]:
            best = (score, p, f"script matched: {', '.join(sorted(set(hits))[:3])}")
    return best[1], best[2]


def _extract_script_headline(text: str, fallback: str) -> tuple[str, str]:
    """Extract a crisp 2-4 word title and optional key callout phrase directly from spoken words."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return fallback, ""
    tl = t.lower()
    # High-clarity natural pattern extraction (product-agnostic, zero invented claims!)
    callout = ""
    if "follow" in tl or "subscribe" in tl:
        return "Follow & Learn", "NEXT EPISODE"
    if "next episode" in tl:
        return "Coming Up Next", "STAY TUNED"
    if "divided into" in tl and "two" in tl:
        callout = "2 MAIN CATEGORIES"
    elif "high speed" in tl:
        callout = "HIGH SPEED"
    elif "heavier load" in tl or "heavy load" in tl:
        callout = "HEAVIER LOADS"
    elif "save" in tl and "energy" in tl:
        callout = "SAVES ENERGY"
    elif "reduce" in tl and ("wear" in tl or "friction" in tl):
        callout = "REDUCES FRICTION"
    elif "smooth" in tl:
        callout = "SMOOTHER MOTION"
    elif "inner" in tl and "outer" in tl:
        callout = "INNER & OUTER RING"
    elif "cylindrical" in tl or "roller" in tl and "load" in tl:
        callout = "CYLINDRICAL ROLLERS"
    elif "difference" in tl:
        callout = "KEY DIFFERENCE"

    # Build concise headline from meaningful spoken words (skip contractions like "let's", "we'll")
    words = [w.strip(".,?!:;\"'()") for w in t.split()]
    kept = [
        w for w in words
        if len(w) >= 3 and "'" not in w and w.lower() not in GENERIC_WORDS
    ]
    if kept:
        # Remove leading duplicate noise
        uniq: list[str] = []
        for w in kept:
            if w.lower() not in [u.lower() for u in uniq]:
                uniq.append(w)
            if len(uniq) >= 3:
                break
        headline = " ".join(uniq).title()[:26]
    else:
        headline = fallback
    return headline, callout


def _render_callout_png(out_png: Path, badge_text: str, *, accent_hex: str = "#f5c96a", scale_base: int = 1080) -> Path:
    """Render a crisp floating benefit/keyword callout badge derived directly from the script."""
    from PIL import Image, ImageDraw
    s = max(0.55, scale_base / 1080.0)
    f_txt = _load_font(int(30 * s), bold=True)
    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    bb = ImageDraw.Draw(dummy).textbbox((0, 0), badge_text.upper(), font=f_txt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    px, py = int(34 * s), int(16 * s)
    cw, ch = tw + px * 2 + int(12 * s), th + py * 2
    img = Image.new("RGBA", (cw + int(16 * s), ch + int(16 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ar, ag, ab = _hex_to_rgb(accent_hex)
    tr, tg, tb = _readable_accent_rgb(accent_hex)
    ox, oy = int(8 * s), int(8 * s)
    rad = int(14 * s)
    d.rounded_rectangle([ox + 3, oy + 5, ox + cw + 3, oy + ch + 5], radius=rad, fill=(0, 0, 0, 130))
    d.rounded_rectangle([ox, oy, ox + cw, oy + ch], radius=rad, fill=(10, 14, 22, 232), outline=(255, 255, 255, 85), width=max(2, int(2.0 * s)))
    # Refined accent dot on left instead of loud box outline
    dot_r = max(4, int(6 * s))
    dx, dy = ox + int(18 * s), oy + ch // 2
    d.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r], fill=(tr, tg, tb, 255))
    d.text((ox + px + int(10 * s), oy + py - int(2 * s)), badge_text.upper(), font=f_txt, fill=(255, 255, 255, 255))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, "PNG")
    return out_png


def _discover_client_broll(
    client_dir: Path | None,
    ep_raw_dir: Path | None,
    src_video: Path,
    prompt_keywords: set[str],
    limit: int = 12,
) -> list[Path]:
    """Find best matching real images/B-roll clips strictly from this client's own folders."""
    pool: list[Path] = []
    scan_dirs: list[Path] = []
    if ep_raw_dir and ep_raw_dir.exists():
        scan_dirs.append(ep_raw_dir)
    if client_dir:
        for sub in ("assets/broll", "assets/images", "assets/products", "assets/photos"):
            d = client_dir / sub
            if d.exists():
                scan_dirs.append(d)

    seen_res: set[Path] = set()
    src_res = src_video.resolve()
    raw_res = ep_raw_dir.resolve() if (ep_raw_dir and ep_raw_dir.exists()) else None
    for d in scan_dirs:
        is_raw_ep = (raw_res is not None and d.resolve() == raw_res)
        for f in sorted(d.iterdir()):
            if not f.is_file():
                continue
            ext = f.suffix.lower()
            if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS:
                continue
            # From episode raw folder, use only still images (avoid pulling main talking-head sync.mp4 as B-roll!)
            if is_raw_ep and ext in VIDEO_EXTS:
                continue
            if "thumb" in f.stem.lower() or "sheet" in f.stem.lower() or "preview" in f.stem.lower():
                continue
            fr = f.resolve()
            if fr == src_res or fr in seen_res:
                continue
            seen_res.add(fr)
            pool.append(f)

    if not pool:
        return []

    def _topic_key(p: Path) -> str:
        clean = re.sub(r"^(real|broll|clip|img|photo|stock)[_\-\s]+", "", p.stem.lower())
        return re.split(r"[\d_\-\s]", clean)[0] or clean

    def _score(p: Path) -> tuple[int, int, str]:
        nm = p.stem.lower()
        kw_hits = sum(1 for k in prompt_keywords if k in nm)
        # Prefer clips/images matched to prompt, then real_* named B-roll videos, then images
        kind_bonus = 2 if ("real_" in nm) else (1 if p.suffix.lower() in VIDEO_EXTS else 0)
        return (-kw_hits, -kind_bonus, p.name.lower())

    pool.sort(key=_score)
    # Pick diverse topics first (e.g. "car" AND "washer" rather than 2 car clips!)
    chosen: list[Path] = []
    used_topics: set[str] = set()
    for p in pool:
        tp = _topic_key(p)
        if tp in used_topics and len(pool) > limit:
            continue
        chosen.append(p)
        used_topics.add(tp)
        if len(chosen) >= limit:
            break
    if len(chosen) < limit:
        for p in pool:
            if p not in chosen:
                chosen.append(p)
            if len(chosen) >= limit:
                break
    return chosen


def _find_client_logo(client_dir: Path | None) -> Path | None:
    if not client_dir:
        return None
    lg_dir = client_dir / "assets" / "logos"
    if not lg_dir.exists():
        return None
    logos = sorted(p for p in lg_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    return logos[0] if logos else None


def _readable_accent_rgb(hx: str, default: tuple[int, int, int] = (245, 201, 106)) -> tuple[int, int, int]:
    """Ensure accent text drawn on dark glass pills stays bright and WCAG-readable."""
    r, g, b = _hex_to_rgb(hx, default)
    # Relative luminance approximation; lift dark saturated hues (e.g. #ff0000 -> soft bright coral-red)
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    if lum < 0.48:
        mix = min(0.55, (0.55 - lum) * 1.15)
        r = int(round(r + (255 - r) * mix))
        g = int(round(g + (255 - g) * mix))
        b = int(round(b + (255 - b) * mix))
    return r, g, b


def _render_pill_png(
    out_png: Path,
    text: str,
    *,
    subtext: str = "",
    accent_hex: str = "#f5c96a",
    scale_base: int = 1080,
    style: str = "hook",
) -> Path:
    """Render a crisp anti-aliased RGBA glass-pill title or chapter badge using Pillow."""
    from PIL import Image, ImageDraw
    s = max(0.55, scale_base / 1080.0)
    f_main = _load_font(int((34 if style == "hook" else 24) * s), bold=True)
    f_sub = _load_font(int(17 * s), bold=True)
    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    dr = ImageDraw.Draw(dummy)
    t_box = dr.textbbox((0, 0), text, font=f_main)
    tw, th = t_box[2] - t_box[0], t_box[3] - t_box[1]
    sw, sh = (0, 0)
    if subtext:
        s_box = dr.textbbox((0, 0), subtext.upper(), font=f_sub)
        sw, sh = s_box[2] - s_box[0], s_box[3] - s_box[1]

    pad_x = int((32 if style == "hook" else 22) * s)
    pad_y = int((22 if style == "hook" else 14) * s)
    bar_w = max(4, int((7 if style == "hook" else 5) * s))
    gap = int(12 * s) if subtext else 0
    cw = max(tw, sw) + pad_x * 2 + bar_w + int(14 * s)
    ch = th + sh + gap + pad_y * 2
    rad = int((16 if style == "hook" else 12) * s)

    img = Image.new("RGBA", (cw + int(16 * s), ch + int(16 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox, oy = int(8 * s), int(8 * s)
    # Soft drop shadow
    d.rounded_rectangle([ox + int(3 * s), oy + int(5 * s), ox + cw + int(3 * s), oy + ch + int(5 * s)], radius=rad, fill=(0, 0, 0, 115))
    # Dark glass body
    d.rounded_rectangle([ox, oy, ox + cw, oy + ch], radius=rad, fill=(10, 14, 22, 220), outline=(255, 255, 255, 56), width=max(1, int(1.5 * s)))
    # Crisp brand accent stripe
    ar, ag, ab = _hex_to_rgb(accent_hex)
    d.rounded_rectangle([ox + int(10 * s), oy + int(10 * s), ox + int(10 * s) + bar_w, oy + ch - int(10 * s)], radius=max(2, bar_w // 2), fill=(ar, ag, ab, 255))

    tx = ox + pad_x + bar_w + int(6 * s)
    ty = oy + pad_y
    if subtext:
        s_off = s_box[1]
        tr, tg, tb = _readable_accent_rgb(accent_hex)
        d.text((tx, ty - s_off), subtext.upper(), font=f_sub, fill=(tr, tg, tb, 255))
        ty += sh + gap
    d.text((tx, ty - t_box[1]), text, font=f_main, fill=(255, 255, 255, 255))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, "PNG")
    return out_png


def _render_framed_image_card(
    src_img: Path,
    out_png: Path,
    target_w: int,
    target_h: int,
    label: str = "",
    accent_hex: str = "#f5c96a",
) -> Path:
    """Wrap a real client image into a crisp rounded card PNG with border, shadow & clean label."""
    from PIL import Image, ImageDraw, ImageOps
    card_w = max(200, int(target_w))
    card_h = max(140, int(target_h))
    rad = max(10, int(card_w * 0.03))
    pad = max(8, int(card_w * 0.02))
    canvas = Image.new("RGBA", (card_w + pad * 2, card_h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    # Shadow
    d.rounded_rectangle([pad + 4, pad + 6, pad + card_w + 4, pad + card_h + 6], radius=rad, fill=(0, 0, 0, 125))
    # Fit photo cleanly
    photo = Image.open(src_img).convert("RGB")
    photo = ImageOps.fit(photo, (card_w, card_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.45))
    mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card_w, card_h], radius=rad, fill=255)
    canvas.paste(photo, (pad, pad), mask)
    # Sleek editorial glass border (no harsh neon box!)
    d.rounded_rectangle([pad, pad, pad + card_w, pad + card_h], radius=rad, outline=(255, 255, 255, 165), width=max(2, int(card_w * 0.005)))
    if label:
        # Clean auto-label: remove "Stock " prefix and shrink/fit so text never clips off the card
        clean_lbl = re.sub(r"^\s*stock\s+", "", str(label), flags=re.IGNORECASE).strip()
        max_lw = int(card_w * 0.84)
        fs = max(14, int(card_h * 0.085))
        fnt = _load_font(fs, bold=True)
        bb = d.textbbox((0, 0), clean_lbl, font=fnt)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        while lw > max_lw and fs > 12:
            fs -= 2
            fnt = _load_font(fs, bold=True)
            bb = d.textbbox((0, 0), clean_lbl, font=fnt)
            lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        if lw > max_lw and len(clean_lbl) > 6:
            while len(clean_lbl) > 4:
                clean_lbl = clean_lbl[:-1].rstrip()
                bb = d.textbbox((0, 0), clean_lbl + "…", font=fnt)
                if bb[2] - bb[0] <= max_lw:
                    clean_lbl += "…"
                    lw, lh = bb[2] - bb[0], bb[3] - bb[1]
                    break
        px, py = int(fs * 0.7), int(fs * 0.35)
        lx, ly = pad + int(card_w * 0.04), pad + card_h - lh - py * 2 - int(card_h * 0.05)
        d.rounded_rectangle([lx, ly, lx + lw + px * 2, ly + lh + py * 2], radius=int(fs * 0.45), fill=(10, 14, 22, 215))
        d.text((lx + px, ly + py - 2), clean_lbl, font=fnt, fill=(255, 255, 255, 255))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, "PNG")
    return out_png


def _render_logo_bug(logo_path: Path, out_png: Path, max_px: int = 120) -> Path:
    from PIL import Image
    im = Image.open(logo_path).convert("RGBA")
    im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
    # Make slightly translucent so it stays refined
    r, g, b, a = im.split()
    a = a.point(lambda x: int(x * 0.85))
    im = Image.merge("RGBA", (r, g, b, a))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png, "PNG")
    return out_png


def _detect_face_anchor(src: Path, t_sec: float, w: int, h: int) -> tuple[float, float]:
    try:
        import cv2
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return 0.5, 0.36
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(t_sec * fps)))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return 0.5, 0.36
        if YUNET_MODEL.exists():
            det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (frame.shape[1], frame.shape[0]), score_threshold=0.52)
            _, faces = det.detect(frame)
            if faces is not None and len(faces) > 0:
                best = max(faces, key=lambda f: float(f[2]) * float(f[3]))
                fx = (float(best[0]) + float(best[2]) * 0.5) / max(1.0, float(frame.shape[1]))
                fy = (float(best[1]) + float(best[3]) * 0.42) / max(1.0, float(frame.shape[0]))
                return max(0.25, min(0.75, fx)), max(0.18, min(0.55, fy))
    except Exception:
        pass
    return 0.5, 0.36


def _auto_exposure_expr(src: Path) -> str:
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return ""
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        lumas, stds = [], []
        for frac in (0.18, 0.5, 0.82):
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, int(total * frac)))
            ok, f = cap.read()
            if ok and f is not None:
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                lumas.append(float(g.mean()))
                stds.append(float(g.std()))
        cap.release()
        if not lumas:
            return ""
        m, s = float(np.mean(lumas)), float(np.mean(stds))
        if m < 82:
            return "eq=brightness=0.055:contrast=1.06:gamma=1.08"
        if m < 104 and s < 52:
            return "eq=brightness=0.03:contrast=1.07:gamma=1.04"
        if m > 196:
            return "eq=brightness=-0.045:contrast=1.04:gamma=0.95"
        if s < 42:
            return "eq=contrast=1.06:saturation=1.04"
    except Exception:
        pass
    return ""


def _pacing_window(pacing: str) -> tuple[float, float]:
    p = (pacing or "auto").lower()
    if any(k in p for k in ("fast", "reel", "short", "high", "ad", "punch")):
        return 3.5, 5.5
    if any(k in p for k in ("calm", "doc", "slow", "wedding", "netflix")):
        return 7.5, 11.5
    return 5.0, 8.5


def _detect_visual_cuts(src: Path, dur: float, min_scene: float = 2.2) -> list[float]:
    cuts: list[float] = []
    try:
        from scenedetect import ContentDetector, detect
        scenes = detect(str(src), ContentDetector(threshold=26.0, min_scene_len=int(min_scene * 24)))
        if len(scenes) >= 2:
            for _, end_tc in scenes[:-1]:
                t = float(end_tc.get_seconds())
                if min_scene <= t <= dur - min_scene:
                    cuts.append(round(t, 2))
            if cuts:
                return cuts
    except Exception:
        pass
    try:
        import cv2
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return []
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        step = max(1, int(round(fps * 0.4)))
        prev_hist = None
        last_cut = 0.0
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                small = cv2.resize(frame, (160, 90))
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
                cv2.normalize(hist, hist)
                if prev_hist is not None:
                    diff = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                    t = idx / fps
                    if diff > 0.36 and (t - last_cut) >= min_scene and t <= dur - min_scene:
                        cuts.append(round(t, 2))
                        last_cut = t
                prev_hist = hist
            idx += 1
        cap.release()
    except Exception:
        pass
    return cuts


def _detect_silence_midpoints(src: Path, dur: float) -> list[float]:
    try:
        r = subprocess.run([
            "ffmpeg", "-hide_banner", "-i", str(src),
            "-af", "silencedetect=noise=-31dB:d=0.35", "-f", "null", "-",
        ], capture_output=True, text=True, timeout=45, creationflags=_NO_WIN)
        starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", r.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", r.stderr)]
        mids = []
        for i, s in enumerate(starts):
            e = ends[i] if i < len(ends) else dur
            m = (s + e) * 0.5
            if 1.8 <= m <= dur - 1.8:
                mids.append(round(m, 2))
        return mids
    except Exception:
        return []


def plan_scenes(src: Path, dur: float, pacing: str = "auto") -> tuple[list[tuple[float, float]], str]:
    if dur < 6.0:
        return [(0.0, round(dur, 2))], "single_short_clip"
    min_s, max_s = _pacing_window(pacing)
    target_s = (min_s + max_s) * 0.5

    visual_cuts = _detect_visual_cuts(src, dur, min_scene=max(2.0, min_s * 0.65))
    if len(visual_cuts) >= 2:
        pts = [0.0] + visual_cuts + [dur]
        final_pts = [0.0]
        for a, b in zip(pts[:-1], pts[1:]):
            seg = b - a
            if seg > max_s * 1.9:
                n = max(2, int(round(seg / target_s)))
                for k in range(1, n):
                    final_pts.append(round(a + seg * (k / n), 2))
            final_pts.append(round(b, 2))
        return [(a, b) for a, b in zip(final_pts[:-1], final_pts[1:]) if b - a >= 1.2], "visual_cuts"

    desired_n = max(2, min(8, int(round(dur / target_s))))
    ideal_cuts = [dur * (k / desired_n) for k in range(1, desired_n)]
    pauses = _detect_silence_midpoints(src, dur)
    if pauses:
        chosen: list[float] = []
        last = 0.0
        for target in ideal_cuts:
            cands = [p for p in pauses if abs(p - target) <= target_s * 0.55 and p - last >= max(2.2, min_s * 0.55) and dur - p >= 2.0]
            if cands:
                pick = min(cands, key=lambda p: abs(p - target))
                chosen.append(pick)
                last = pick
            elif target - last >= max(2.8, min_s * 0.65) and dur - target >= 2.2:
                chosen.append(round(target, 2))
                last = round(target, 2)
        if chosen:
            pts = [0.0] + sorted(set(chosen)) + [round(dur, 2)]
            return [(a, b) for a, b in zip(pts[:-1], pts[1:]) if b - a >= 1.2], "silence_beats"

    pts = [0.0] + [round(t, 2) for t in ideal_cuts] + [round(dur, 2)]
    return [(a, b) for a, b in zip(pts[:-1], pts[1:]) if b - a >= 1.2], "pacing_beats"


def _role_for(idx: int, total: int) -> str:
    if idx == 0:
        return "Hook"
    if idx == total - 1 and total >= 2:
        return "Closing / CTA"
    if idx < len(ROLE_NAMES) - 1:
        return ROLE_NAMES[idx]
    return f"Beat {idx + 1}"


def _resolve_tx(tx_pref: str, idx: int, total: int) -> str:
    if idx == 0:
        return "none"
    pref = (tx_pref or "auto_cinema").lower().strip()
    if pref in ("hard_cut", "crisp_hard_cut", "cut"):
        return "hard_cut"
    if pref in XFADE_TRANSITIONS and pref not in ("auto", "auto_cinema"):
        return pref
    # Auto Cinema Rhythm — genuine varied optical transitions on every scene!
    if idx == total - 1:
        return "luma_fade"
    cycle = ["dissolve", "whip_left", "zoom_in", "circle_open", "whip_right", "slide_left"]
    return cycle[(idx - 1) % len(cycle)]


def _maybe_build_captions_ass(
    src: Path,
    analysis_dir: Path | None,
    work_dir: Path,
    w: int,
    h: int,
    accent_hex: str,
    style: str = "editorial_frameless",
) -> tuple[Path | None, int]:
    """Generate/reuse cached faster-whisper transcript and return crisp modern .ass captions file."""
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        return None, 0

    sig = hashlib.sha1(f"{src.resolve()}|{src.stat().st_size}|{src.stat().st_mtime_ns}".encode("utf-8")).hexdigest()[:12]
    cache_dir = (analysis_dir or work_dir) / "auto_captions"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tr_json = cache_dir / f"transcript_{sig}.json"

    if not tr_json.exists():
        try:
            sys.path.insert(0, str(SRC / "audio"))
            from local_transcribe import decode_audio_ffmpeg
            from faster_whisper import WhisperModel
            audio = decode_audio_ffmpeg(src, 16000)
            model = WhisperModel("base", device="cpu", compute_type="int8")
            segs_raw, _ = model.transcribe(audio, word_timestamps=True, vad_filter=True)
            segs = []
            for seg in segs_raw:
                words = [{"word": wd.word, "start": round(wd.start, 2), "end": round(wd.end, 2)} for wd in (seg.words or [])]
                segs.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": seg.text.strip(), "words": words})
            tr_json.write_text(json.dumps({"segments": segs}, indent=2), encoding="utf-8")
        except Exception:
            return None, 0

    try:
        data = json.loads(tr_json.read_text(encoding="utf-8"))
        if not data.get("segments"):
            return None, 0
        sys.path.insert(0, str(SRC / "graphics"))
        from captions_builder import build_html
        aspect = "9:16" if h > w else ("1:1" if abs(h - w) < 100 else "16:9")
        res = "4k" if max(w, h) >= 2500 else "1080p"
        ass_out = work_dir / "captions_auto.ass"
        html_out = work_dir / "captions_auto.html"
        info = build_html(
            str(tr_json), str(html_out), "captions-auto",
            accent_hex, "#60a5fa", [],
            None, style, res, aspect, None, ass_out,
        )
        if ass_out.exists() and info.get("groups", 0) > 0:
            return ass_out, int(info.get("groups", 0))
    except Exception:
        return None, 0
    return None, 0


def build_multi_scene_edit(
    src: Path,
    scenes_dir: Path,
    clean_out: Path,
    *,
    prompt: str = "",
    pacing: str = "auto",
    transition_style: str = "auto",
    caption_style: str = "auto",
    caption_placement: str = "auto",
    camera_style: str = "auto",
    lut_path: Path | None = None,
    clarity: float = 0.14,
    fix_exposure: bool = True,
    target_lufs: float = -14.0,
    enable_split: bool = True,
    enable_elements: bool = True,
    enable_broll: bool = True,
    enable_sfx: bool = True,
    enable_captions: bool = True,
    enable_progress_bar: bool = True,
    music_mode: str = "auto",
    episode_title: str = "",
    accent_hex: str = "#f5c96a",
    client_dir: Path | None = None,
    ep_raw_dir: Path | None = None,
    analysis_dir: Path | None = None,
    custom_edl: dict[str, Any] | None = None,
    priority_broll_paths: list[Path] | None = None,
    priority_music_path: Path | None = None,
    brief_notes: str = "",
    business_summary: str = "",
    progress_cb: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Full prompt-driven multi-scene edit with transitions, B-roll/images, animated elements, music, SFX & captions."""
    info = _probe_video(src)
    w, h, fps, dur, has_audio = info["width"], info["height"], info["fps"], info["duration"], info["has_audio"]
    even_w, even_h = (w // 2) * 2, (h // 2) * 2
    scale_base = min(even_w, even_h)

    import creative_presets
    sys.path.insert(0, str(SRC / "graphics"))
    import spatial_captions
    eff_cap_style = creative_presets.detect_caption_style_from_prompt(prompt, caption_style)
    eff_cap_place = creative_presets.detect_placement_from_prompt(prompt, caption_placement)
    eff_cam_style = creative_presets.detect_camera_style_from_prompt(prompt, camera_style)
    face_box = spatial_captions.detect_face_box_norm(src, sample_sec=min(1.5, dur * 0.2))
    placement_cfg = spatial_captions.resolve_ass_placement(eff_cap_place, even_w, even_h, face_box)

    directives = parse_prompt_directives(
        prompt,
        requested_tx=transition_style,
        requested_music=music_mode,
        requested_lut=lut_path.name if (lut_path and lut_path.exists()) else "",
    )
    eff_tx = directives["transition_mode"]
    eff_pacing = directives["pacing_override"] or pacing
    eff_lut = (LUTS_DIR / directives["lut_override"]) if directives["lut_override"] else lut_path
    if eff_lut and not eff_lut.exists():
        eff_lut = None

    use_music = bool(directives["want_music"])
    use_broll = bool(enable_broll and directives["want_broll"])
    use_elements = bool(enable_elements and directives["want_elements"])
    use_sfx = bool(enable_sfx and directives["want_sfx"])
    use_captions = bool(enable_captions and directives["want_captions"])
    use_bar = bool(enable_progress_bar and directives["want_progress_bar"])

    if progress_cb:
        progress_cb(10, "[1/5] Detecting scenes, prompt mood & client assets...")

    if enable_split:
        ranges, method = plan_scenes(src, dur, pacing=eff_pacing)
    else:
        ranges, method = [(0.0, round(dur, 2))], "single_pass"

    if scenes_dir.exists():
        shutil.rmtree(scenes_dir, ignore_errors=True)
    ov_dir = scenes_dir / "_overlays"
    ov_dir.mkdir(parents=True, exist_ok=True)
    clean_out.parent.mkdir(parents=True, exist_ok=True)

    # Real Installed-Tools Orchestrator (RNNoise, librosa, auto-editor, ImageMagick, Inkscape, rembg, etc.)
    sys.path.insert(0, str(SRC / "core"))
    import toolchain_runner
    tools_used: list[str] = ["FFmpeg", "OpenCV", "Pillow"]
    tools_skipped: list[str] = []

    # Optional auto-editor dead-silence pass when user asks for tight / silence-free pacing
    active_src = src
    ae_out = ov_dir / "tight_auto_editor.mp4"
    ae_ok, ae_note = toolchain_runner.maybe_run_auto_editor(src, ae_out, prompt)
    if ae_ok and ae_out.exists():
        active_src = ae_out
        info = _probe_video(active_src)
        dur = info["duration"]
        tools_used.append("auto-editor")
    else:
        tools_skipped.append(f"auto-editor: {ae_note}")

    # STEP 1 (FIRST!): Load or transcribe the actual video script BEFORE picking ANY scene, B-roll, or element!
    _b_name = ""
    _b_glossary: dict[str, str] = {}
    if client_dir and (client_dir / "brand.json").exists():
        try:
            _bd = json.loads((client_dir / "brand.json").read_text(encoding="utf-8"))
            _b_name = str(_bd.get("business_name") or "").strip()
            _b_glossary = dict(_bd.get("spelling_fixes") or _bd.get("glossary") or {})
        except Exception:
            pass
    _wh_prompt = " ".join(x for x in [_b_name, business_summary[:140]] if x).strip()
    script_segs, cached_tr_json = _load_or_transcribe_script(
        active_src, analysis_dir, ov_dir, progress_cb=progress_cb, initial_prompt=_wh_prompt
    ) if has_audio else ([], None)
    if script_segs and (_b_name or _b_glossary):
        script_segs = fix_transcript_brand_spelling(script_segs, _b_name, _b_glossary)
        _fixed_tr = ov_dir / "transcript_fixed.json"
        _fixed_tr.write_text(json.dumps({"segments": script_segs}, indent=2), encoding="utf-8")
        cached_tr_json = _fixed_tr
    if script_segs:
        tools_used.append("faster-whisper")
    if YUNET_MODEL.exists():
        tools_used.append("YuNet")
    if method == "visual_cuts":
        tools_used.append("PySceneDetect")

    # Discover ALL available real client images/B-roll (explicit prompt attachments go FIRST!)
    discovered_pool = _discover_client_broll(client_dir, ep_raw_dir, src, set(directives["keywords"]), limit=16) if use_broll else []
    prio_paths = [p for p in (priority_broll_paths or []) if p and p.exists() and p.resolve() != src.resolve()]
    broll_pool: list[Path] = []
    seen_bp: set[Path] = set()
    for p in prio_paths + discovered_pool:
        pr = p.resolve()
        if pr not in seen_bp:
            seen_bp.add(pr)
            broll_pool.append(p)
    logo_path = _find_client_logo(client_dir) if use_elements else None

    # Use pasted Web Bridge EDL if provided; otherwise ask connected external AI (auto-failover!)
    ai_edl: dict[str, Any] | None = custom_edl if (isinstance(custom_edl, dict) and custom_edl.get("scenes")) else None
    plan_engine = "local_script_matcher"
    if ai_edl:
        plan_engine = f"web:{ai_edl.get('_provider', 'custom_json')} ({ai_edl.get('_model', 'pasted')})".strip()
    elif script_segs:
        try:
            sys.path.insert(0, str(SRC / "core"))
            import ai_router
            b_names = [p.name for p in broll_pool]
            if progress_cb:
                progress_cb(13, "[1/5] Matching script to scenes, B-roll & callout elements...")
            ai_edl = ai_router.generate_script_edl(
                script_segs, b_names, prompt, dur,
                business_summary=business_summary,
                brief_notes=brief_notes,
                attached_files=[p.name for p in prio_paths],
            )
            if ai_edl and ai_edl.get("scenes"):
                plan_engine = f"ai:{ai_edl.get('_provider', 'external')} ({ai_edl.get('_model', '')})".strip()
        except Exception:
            ai_edl = None

    # If AI or transcript segments exist, build scene ranges directly from the spoken script!
    ai_scene_map: dict[int, dict[str, Any]] = {}
    if enable_split and ai_edl and len(ai_edl.get("scenes") or []) >= 2:
        new_ranges: list[tuple[float, float]] = []
        for idx_a, sc_a in enumerate(ai_edl["scenes"][:10]):
            a_s = max(0.0, float(sc_a.get("start") or 0.0))
            a_e = min(dur, float(sc_a.get("end") or dur))
            if a_e - a_s >= 1.2:
                ai_scene_map[len(new_ranges)] = sc_a
                new_ranges.append((round(a_s, 2), round(a_e, 2)))
        if len(new_ranges) >= 2:
            ranges = new_ranges
            method = f"ai_script_{ai_edl.get('_provider', 'edl')}"
    elif enable_split and len(script_segs) >= 2:
        seg_ranges: list[tuple[float, float]] = []
        for sg in script_segs:
            ss = max(0.0, float(sg.get("start") or 0.0))
            se = min(dur, float(sg.get("end") or ss + 3.0))
            if seg_ranges and ss - seg_ranges[-1][1] <= 1.2 and (se - seg_ranges[-1][0]) < 3.0:
                seg_ranges[-1] = (seg_ranges[-1][0], round(se, 2))
            elif se - ss >= 1.5:
                seg_ranges.append((round(ss, 2), round(se, 2)))
        if seg_ranges:
            # Cover start (0.0) to end (dur) seamlessly with zero dropped footage
            seg_ranges[0] = (0.0, seg_ranges[0][1])
            seg_ranges[-1] = (seg_ranges[-1][0], round(dur, 2))
            # Snap adjacent boundaries smoothly
            for k in range(len(seg_ranges) - 1):
                mid = round((seg_ranges[k][1] + seg_ranges[k + 1][0]) * 0.5, 2)
                seg_ranges[k] = (seg_ranges[k][0], mid)
                seg_ranges[k + 1] = (mid, seg_ranges[k + 1][1])
            ranges = seg_ranges
            method = "script_sentences"

    def _script_for_range(a: float, b: float) -> str:
        parts = []
        for sg in script_segs:
            ss = float(sg.get("start") or 0.0)
            se = float(sg.get("end") or 0.0)
            if se > a + 0.15 and ss < b - 0.15:
                parts.append(str(sg.get("text") or "").strip())
        return " ".join(parts).strip()

    # Pick music (attached audio track takes #1 priority!) + detect real BPM with librosa!
    if priority_music_path and priority_music_path.exists():
        music_path = priority_music_path
    else:
        ai_music_hint = str((ai_edl or {}).get("music_mood") or "").strip().lower()
        eff_music_mode = directives["music_mode"]
        if eff_music_mode == "auto" and ai_music_hint in ("none", "curiosity", "warm"):
            eff_music_mode = ai_music_hint
        music_path = _pick_music_track(eff_music_mode, prompt + " " + ai_music_hint, client_dir) if use_music else None
    music_bpm: float | None = None
    if music_path:
        music_bpm = toolchain_runner.detect_music_bpm(music_path)
        if music_bpm:
            tools_used.append(f"librosa ({music_bpm:.0f} BPM)")

    # Pre-build crisp visual PNG elements (Hook Title from AI / Episode Title / Script!)
    elements_added: list[str] = []
    hook_title = str((ai_edl or {}).get("hook_title") or episode_title or "").strip()
    if not hook_title:
        if script_segs:
            hook_title, _ = _extract_script_headline(script_segs[0].get("text", ""), src.stem.replace("_", " "))
        else:
            hook_title = src.stem.replace("_", " ")
    hook_title = re.sub(r"(_?4K|_?SYNCED|_?EDIT.*|_?PREVIEW.*|_?MASTER.*)", "", hook_title, flags=re.I).strip(" _-")[:30] or "FEATURED"
    hook_png = _render_pill_png(ov_dir / "el_hook.png", hook_title, subtext="Opening Hook", accent_hex=accent_hex, scale_base=scale_base, style="hook") if use_elements else None
    if hook_png:
        elements_added.append(f"Hook Title ({hook_title})")

    # NEVER stamp a second logo if raw footage already has a burned-in top-edge brand badge!
    protect_top_logo = _detect_top_edge_badge(src, min(1.5, dur * 0.25))
    logo_png = None
    if logo_path and not protect_top_logo:
        logo_png = _render_logo_bug(logo_path, ov_dir / "el_logo.png", max_px=max(72, int(scale_base * 0.085)))
        if logo_png:
            elements_added.append(f"Brand Logo ({logo_path.name})")
    elif protect_top_logo:
        elements_added.append("Top Badge Protected (no duplicate logo)")

    # Exposure, LUT, Clarity (grain=0!)
    exp_expr = _auto_exposure_expr(src) if fix_exposure else ""
    lut_expr = f"lut3d=file='{_esc_filter_path(eff_lut)}':interp=tetrahedral" if eff_lut else ""
    cas_val = max(0.0, min(0.4, float(clarity)))
    cas_expr = f"cas=strength={cas_val:.2f}" if cas_val > 0.01 else ""

    allow_zoom = scale_base >= 1080 and len(ranges) >= 2
    max_zoom = 1.09 if scale_base >= 2160 else (1.06 if scale_base >= 1080 else 1.0)
    anchor_x, anchor_y = _detect_face_anchor(src, min(dur * 0.25, 4.0), even_w, even_h) if allow_zoom else (0.5, 0.38)

    v_enc = [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    ]
    a_enc = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]

    scenes_meta: list[dict[str, Any]] = []
    clip_paths: list[Path] = []
    tx_list: list[str] = []
    broll_used: list[str] = []
    used_broll_files: set[Path] = set()
    total_n = len(ranges)

    # STRICT script-driven B-roll assignment per scene + prioritize user's explicitly attached files!
    broll_slot_map: dict[int, tuple[Path, str]] = {}
    broll_by_name = {p.name.lower(): p for p in broll_pool}
    for idx_sc, (sa, sb) in enumerate(ranges):
        if idx_sc == 0:
            continue  # Keep Opening Hook focused on speaker + Hook Title!
        sc_txt = _script_for_range(sa, sb)
        ai_sc = ai_scene_map.get(idx_sc) or {}
        ai_br = str(ai_sc.get("broll") or "").strip().lower()
        if ai_br and ai_br in broll_by_name and broll_by_name[ai_br] not in used_broll_files:
            bp = broll_by_name[ai_br]
            broll_slot_map[idx_sc] = (bp, f"AI matched script: {ai_sc.get('reason', '')[:48]}")
            used_broll_files.add(bp)
            continue
        if not ai_edl:
            # Local strict matcher: ONLY insert when spoken words in THIS scene match filename/synonyms!
            bp, reason = _match_broll_for_script(sc_txt, broll_pool, used_broll_files, min_score=1)
            if bp is not None:
                broll_slot_map[idx_sc] = (bp, reason)
                used_broll_files.add(bp)
    # Any file explicitly attached to THIS prompt by the user gets placed cleanly even if filename doesn't match script wording
    if prio_paths and len(ranges) >= 2:
        unplaced = [p for p in prio_paths if p not in used_broll_files]
        free_slots = [i for i in range(1, len(ranges)) if i not in broll_slot_map]
        for bp, slot in zip(unplaced, free_slots):
            broll_slot_map[slot] = (bp, "attached directly to prompt")
            used_broll_files.add(bp)

    # Auto-fetch free commercial-safe B-roll ONLY when explicitly requested (`--fetch-stock`)
    # so blind Whisper keyword fragments never pull off-topic maps/drawings into a client video!
    want_stock_fetch = bool(enable_broll and os.environ.get("OVS_FETCH_STOCK", "0") == "1")
    if want_stock_fetch and use_broll and client_dir and len(ranges) >= 2:
        try:
            import stock_media
            if stock_media.get_public_config().get("active_count", 0) > 0:
                stock_dest = client_dir / "assets" / "broll"
                fetched = 0
                for idx_sc, (sa, sb) in enumerate(ranges):
                    if idx_sc == 0 or idx_sc == len(ranges) - 1 or idx_sc in broll_slot_map or fetched >= 3:
                        continue
                    sc_txt = _script_for_range(sa, sb)
                    ai_sc = ai_scene_map.get(idx_sc) or {}
                    q = str(ai_sc.get("title") or "").strip()
                    if not q:
                        q, _ = _extract_script_headline(sc_txt, "")
                    if len(q) >= 4 and "follow" not in q.lower() and "next episode" not in q.lower():
                        sp, sreason = stock_media.fetch_script_broll(q, stock_dest, prefer_video=True, orientation="landscape")
                        if sp is not None and sp not in used_broll_files:
                            broll_slot_map[idx_sc] = (sp, sreason)
                            used_broll_files.add(sp)
                            fetched += 1
                            tag = sreason.split(":")[0].strip() if sreason else "Stock API"
                            if tag not in tools_used:
                                tools_used.append(tag)
        except Exception:
            pass

    # Dynamic Auto Multi-Mix Director: per-scene caption style, placement, camera & transition!
    auto_mix_on = (caption_style == "auto") or (caption_placement == "auto") or (camera_style == "auto")
    pre_scenes_info = [
        {"script_text": _script_for_range(sa, sb), "has_broll": (i in broll_slot_map)}
        for i, (sa, sb) in enumerate(ranges)
    ]
    dynamic_mix = creative_presets.build_dynamic_auto_mix(
        pre_scenes_info,
        prompt,
        requested_cap=caption_style,
        requested_place=caption_placement,
        requested_cam=camera_style,
        requested_tx=eff_tx,
    )
    scene_mix_timed: list[dict[str, Any]] = []

    for idx, (s_start, s_end) in enumerate(ranges):
        s_dur = max(0.5, s_end - s_start)
        num = idx + 1
        sc_script = _script_for_range(s_start, s_end)
        ai_sc = ai_scene_map.get(idx) or {}
        dm = dynamic_mix[idx] if idx < len(dynamic_mix) else {}
        sc_cap_style = dm.get("caption_style") or eff_cap_style
        sc_cap_place = dm.get("caption_placement") or eff_cap_place
        sc_cam_style = dm.get("camera_style") or eff_cam_style
        scene_mix_timed.append({
            "start": s_start, "end": s_end,
            "caption_style": sc_cap_style,
            "caption_placement": sc_cap_place,
            "camera_style": sc_cam_style,
        })
        fallback_role = _role_for(idx, total_n)
        local_title, local_callout = _extract_script_headline(sc_script, fallback_role)
        role = str(ai_sc.get("title") or local_title or fallback_role)[:30]
        callout_txt = str(ai_sc.get("callout") or local_callout or "").strip()[:28]
        ai_tx = str(ai_sc.get("transition") or "").strip().lower()
        if idx == 0:
            tx_in = "none"
        elif ai_tx in XFADE_TRANSITIONS and eff_tx in ("auto", "auto_cinema"):
            tx_in = ai_tx
        elif auto_mix_on and eff_tx in ("auto", "auto_cinema") and dm.get("transition_in"):
            tx_in = dm["transition_in"]
        else:
            tx_in = _resolve_tx(eff_tx, idx, total_n)
        tx_list.append(tx_in)

        if not allow_zoom or sc_cam_style == "calm_tripod":
            zoom = 1.0
            framing = "Locked Tripod (1.00x)"
        elif sc_cam_style == "snap_hook_zoom":
            zoom = 1.09 if idx == 0 else (1.06 if idx % 2 == 1 else 1.0)
            framing = "Snap Hook Zoom (animated)" if idx == 0 else f"Follow Zoom ({zoom:.2f}x)"
        elif sc_cam_style == "punch_zoom":
            zoom = 1.08 if (idx == 0 or idx % 2 == 1) else 1.04
            framing = f"Punch Zoom ({zoom:.2f}x)"
        elif sc_cam_style == "handheld_doc":
            zoom = 1.05
            framing = "Handheld Doc (1.05x)"
        elif sc_cam_style == "orbit_drift":
            zoom = 1.06
            framing = "Gentle Drift (1.06x)"
        elif sc_cam_style == "ken_burns_push":
            zoom = 1.07
            framing = "Slow Push-In (1.07x)"
        elif idx == 0:
            zoom = 1.05
            framing = "Tight Hook (1.05x)"
        elif idx == total_n - 1:
            zoom = 1.0
            framing = "Wide Closing (1.00x)"
        elif idx % 2 == 1:
            zoom = max_zoom
            framing = f"Medium Close-Up ({zoom:.2f}x)"
        else:
            zoom = 1.0
            framing = "Wide Shot (1.00x)"

        vf_base: list[str] = []
        n_frames_sc = max(12, int(round(s_dur * fps)))
        # Keep top headroom protected (if top badge detected, lock y=0% so burned-in logo NEVER clips!)
        safe_anchor_y = 0.0 if protect_top_logo else max(0.0, min(0.55, anchor_y * 0.72))
        if zoom > 1.005:
            cw = max(2, (int(round(even_w / zoom)) // 2) * 2)
            ch = max(2, (int(round(even_h / zoom)) // 2) * 2)
            base_cx = max(0.0, min(float(even_w - cw), anchor_x * even_w - cw / 2.0))
            base_cy = max(0.0, min(float(even_h - ch), safe_anchor_y * even_h))
            if sc_cam_style == "handheld_doc" and even_w - cw >= 12 and even_h - ch >= 12:
                mx = min(8.0, (even_w - cw) * 0.35)
                my = min(6.0, (even_h - ch) * 0.35)
                vf_base.append(f"crop={cw}:{ch}:'{base_cx:.1f}+{mx:.1f}*sin(t*1.9)':'{base_cy:.1f}+{my:.1f}*cos(t*1.4)'")
                vf_base.append(f"scale={even_w}:{even_h}:flags=lanczos")
            elif sc_cam_style == "orbit_drift" and even_w - cw >= 16:
                span = min(float(even_w - cw), max(12.0, (even_w - cw) * 0.85))
                start_x = max(0.0, min(float(even_w - cw) - span, base_cx - span / 2.0))
                direction = 1 if idx % 2 == 0 else -1
                if direction == 1:
                    vf_base.append(f"crop={cw}:{ch}:'{start_x:.1f}+{span:.1f}*0.5*(1-cos(3.14159*min(1\\,t/{max(0.5,s_dur):.2f})))':{int(round(base_cy))}")
                else:
                    vf_base.append(f"crop={cw}:{ch}:'{start_x+span:.1f}-{span:.1f}*0.5*(1-cos(3.14159*min(1\\,t/{max(0.5,s_dur):.2f})))':{int(round(base_cy))}")
                vf_base.append(f"scale={even_w}:{even_h}:flags=lanczos")
            elif sc_cam_style == "snap_hook_zoom":
                # Animated fast punch-in (1.00 -> 1.09 -> ease back to 1.035) preserving exact FPS & resolution!
                f_peak = max(6, int(round(0.45 * fps)))
                f_settle = max(f_peak + 8, int(round(1.6 * fps)))
                z_expr = f"if(lt(on\\,{f_peak})\\,1.0+0.09*(on/{f_peak})\\,if(lt(on\\,{f_settle})\\,1.09-0.055*((on-{f_peak})/({f_settle-f_peak}))\\,1.035+0.02*(on/{n_frames_sc})))"
                vf_base.append(f"zoompan=z='{z_expr}':x='clip((iw-iw/zoom)*{anchor_x:.3f}\\,0\\,iw-iw/zoom)':y='clip((ih-ih/zoom)*{safe_anchor_y:.3f}\\,0\\,ih-ih/zoom)':d=1:s={even_w}x{even_h}:fps={fps:.3f}")
            elif sc_cam_style == "punch_zoom":
                # Snappy eased retention push (1.00 -> zoom over 0.55s, subtle hold)
                f_ease = max(8, int(round(0.55 * fps)))
                z_delta = round(zoom - 1.0, 3)
                z_expr = f"if(lt(on\\,{f_ease})\\,1.0+{z_delta}*(0.5*(1-cos(3.14159*on/{f_ease})))\\,{zoom:.3f})"
                vf_base.append(f"zoompan=z='{z_expr}':x='clip((iw-iw/zoom)*{anchor_x:.3f}\\,0\\,iw-iw/zoom)':y='clip((ih-ih/zoom)*{safe_anchor_y:.3f}\\,0\\,ih-ih/zoom)':d=1:s={even_w}x{even_h}:fps={fps:.3f}")
            elif sc_cam_style == "ken_burns_push":
                # Silky smooth cinema push-in across entire scene!
                z_delta = round(zoom - 1.0, 3)
                z_expr = f"1.0+{z_delta}*(0.5*(1-cos(3.14159*min(1\\,on/{n_frames_sc}))))"
                vf_base.append(f"zoompan=z='{z_expr}':x='clip((iw-iw/zoom)*{anchor_x:.3f}\\,0\\,iw-iw/zoom)':y='clip((ih-ih/zoom)*{safe_anchor_y:.3f}\\,0\\,ih-ih/zoom)':d=1:s={even_w}x{even_h}:fps={fps:.3f}")
            else:
                vf_base.append(f"crop={cw}:{ch}:{int(round(base_cx))}:{int(round(base_cy))}")
                vf_base.append(f"scale={even_w}:{even_h}:flags=lanczos")
        else:
            vf_base.append(f"scale={even_w}:{even_h}:flags=lanczos")
        if exp_expr:
            vf_base.append(exp_expr)
        if lut_expr:
            vf_base.append(lut_expr)
        if zoom > 1.02:
            vf_base.append("eq=contrast=1.03")
        if cas_expr:
            vf_base.append(cas_expr)
        vf_base.append("setsar=1,format=rgba")

        inputs = ["-ss", f"{s_start:.3f}", "-t", f"{s_dur:.3f}", "-i", str(src)]
        fc = [f"[0:v]{','.join(vf_base)}[vbase]"]
        cur_v = "[vbase]"
        in_idx = 1
        sc_elements: list[str] = []
        sc_broll = ""

        # Animated element: Hook title card (Scene 1) OR chapter pill (Scenes 2..N)
        if use_elements:
            if idx == 0 and hook_png:
                el_png = hook_png
                el_dur = min(3.2, max(1.2, s_dur - 0.3))
                y_pos = f"{int(even_h * 0.14)}"
                sc_elements.append(f"Hook Title")
            else:
                el_png = _render_pill_png(
                    ov_dir / f"el_ch_{num:02d}.png",
                    role,
                    subtext=f"Scene {num:02d} / {total_n:02d}",
                    accent_hex=accent_hex,
                    scale_base=scale_base,
                    style="chapter",
                )
                el_dur = min(2.8, max(1.0, s_dur - 0.3))
                y_pos = f"{int(even_h * 0.08)}"
                sc_elements.append(f"Chapter Pill ({role})")
                elements_added.append(f"S{num:02d} Pill ({role})")

            inputs += ["-loop", "1", "-t", f"{s_dur:.3f}", "-i", str(el_png)]
            fade_out_st = max(0.3, el_dur - 0.35)
            # Smooth fade + gentle slide-down entrance animation!
            fc.append(f"[{in_idx}:v]format=rgba,fade=t=in:st=0.15:d=0.35:alpha=1,fade=t=out:st={fade_out_st:.2f}:d=0.35:alpha=1[el{in_idx}]")
            x_expr = "(W-w)/2" if idx == 0 else f"{int(even_w * 0.055)}"
            y_anim = f"if(lt(t,0.55),{y_pos}-28*(1-(t-0.15)/0.40),{y_pos})"
            fc.append(f"{cur_v}[el{in_idx}]overlay=x={x_expr}:y='{y_anim}':enable='between(t,0.12,{el_dur:.2f})':eval=frame[vel{in_idx}]")
            cur_v = f"[vel{in_idx}]"
            in_idx += 1

        # Subtle client brand logo bug in top-right safe area
        if logo_png:
            inputs += ["-loop", "1", "-t", f"{s_dur:.3f}", "-i", str(logo_png)]
            lx = even_w - int(even_w * 0.055)
            ly = int(even_h * 0.055)
            fc.append(f"{cur_v}[{in_idx}:v]overlay=x={lx}-w:y={ly}[vlg{in_idx}]")
            cur_v = f"[vlg{in_idx}]"
            in_idx += 1

        # Real script-matched client image/B-roll floating card OR script-derived animated Callout Badge!
        broll_entry = broll_slot_map.get(idx)
        broll_asset = broll_entry[0] if broll_entry else None
        broll_reason = broll_entry[1] if broll_entry else ""
        if broll_asset and broll_asset.exists():
            card_w = max(240, (int(even_w * (0.68 if even_h > even_w else 0.40)) // 2) * 2)
            card_h = max(160, (int(card_w * 9 / 16) // 2) * 2)
            b_start = 0.6 if s_dur > 3.5 else 0.25
            b_end = min(s_dur - 0.35, b_start + min(3.8, s_dur * 0.62))
            if b_end - b_start >= 0.9:
                nice_lbl = re.sub(r"[_\-]+", " ", re.sub(r"\d{3,}", "", broll_asset.stem)).replace("real ", "").strip().title()[:26]
                if broll_asset.suffix.lower() in IMAGE_EXTS:
                    img_for_card = broll_asset
                    # Optional ImageMagick crisp photo polish before framing
                    mk_img = ov_dir / f"mk_{num:02d}.png"
                    if toolchain_runner.polish_image_with_magick(broll_asset, mk_img):
                        img_for_card = mk_img
                        if "ImageMagick" not in tools_used:
                            tools_used.append("ImageMagick")
                    # Optional rembg cutout ONLY when user prompt asks for cutout / transparent / remove background
                    if any(k in (prompt or "").lower() for k in ("cutout", "remove bg", "remove background", "transparent")):
                        rb_img = ov_dir / f"rb_{num:02d}.png"
                        if toolchain_runner.cutout_image_with_rembg(img_for_card, rb_img):
                            img_for_card = rb_img
                            if "rembg" not in tools_used:
                                tools_used.append("rembg")
                    card_png = _render_framed_image_card(img_for_card, ov_dir / f"broll_{num:02d}.png", card_w, card_h, nice_lbl, accent_hex)
                    inputs += ["-loop", "1", "-t", f"{s_dur:.3f}", "-i", str(card_png)]
                    fc.append(
                        f"[{in_idx}:v]format=rgba,"
                        f"fade=t=in:st={b_start:.2f}:d=0.35:alpha=1,"
                        f"fade=t=out:st={max(b_start + 0.3, b_end - 0.35):.2f}:d=0.35:alpha=1[br{in_idx}]"
                    )
                else:
                    inputs += ["-stream_loop", "-1", "-t", f"{s_dur:.3f}", "-i", str(broll_asset)]
                    fc.append(
                        f"[{in_idx}:v]scale={card_w}:{card_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                        f"crop={card_w}:{card_h},format=rgba,"
                        f"pad={card_w + 10}:{card_h + 10}:5:5:color={accent_hex}@0.90,"
                        f"fade=t=in:st={b_start:.2f}:d=0.30:alpha=1,"
                        f"fade=t=out:st={max(b_start + 0.3, b_end - 0.30):.2f}:d=0.30:alpha=1[br{in_idx}]"
                    )
                by = int(even_h * (0.48 if even_h > even_w else 0.36))
                fc.append(f"{cur_v}[br{in_idx}]overlay=x=(W-w)/2:y={by}:enable='between(t,{b_start:.2f},{b_end:.2f})'[vbr{in_idx}]")
                cur_v = f"[vbr{in_idx}]"
                in_idx += 1
                sc_broll = broll_asset.name
                broll_used.append(f"S{num:02d}: {broll_asset.name}")
        elif use_elements and callout_txt and idx > 0:
            # No unrelated B-roll! Show crisp animated callout pill cleanly in upper-third/lower-safe (never colliding with captions!)
            co_png = _render_callout_png(ov_dir / f"co_{num:02d}.png", callout_txt, accent_hex=accent_hex, scale_base=scale_base)
            co_st = 0.55 if s_dur > 2.5 else 0.2
            co_end = min(s_dur - 0.3, co_st + 2.8)
            if co_end - co_st >= 0.8:
                inputs += ["-loop", "1", "-t", f"{s_dur:.3f}", "-i", str(co_png)]
                fc.append(
                    f"[{in_idx}:v]format=rgba,"
                    f"fade=t=in:st={co_st:.2f}:d=0.30:alpha=1,"
                    f"fade=t=out:st={max(co_st + 0.2, co_end - 0.30):.2f}:d=0.30:alpha=1[co{in_idx}]"
                )
                cy = int(even_h * (0.14 if even_h > even_w else 0.14))
                fc.append(f"{cur_v}[co{in_idx}]overlay=x=(W-w)/2:y={cy}:enable='between(t,{co_st:.2f},{co_end:.2f})'[vco{in_idx}]")
                cur_v = f"[vco{in_idx}]"
                in_idx += 1
                sc_elements.append(f"Callout ({callout_txt})")
                elements_added.append(f"S{num:02d} Callout ({callout_txt})")

        fc.append(f"{cur_v}format=yuv420p[vout]")

        clip_path = scenes_dir / f"scene_{num:02d}.mp4"
        thumb_path = scenes_dir / f"scene_{num:02d}.jpg"

        if progress_cb:
            pct = 18 + int(((idx + 1) / max(1, total_n)) * 40)
            progress_cb(pct, f"[2/5] Rendering Scene {num}/{total_n}: {role}" + (f" + {sc_broll}" if sc_broll else "") + "...")

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]"]
        if has_audio:
            cmd += ["-map", "0:a", "-af", "highpass=f=70,lowpass=f=15000,acompressor=threshold=-20dB:ratio=2.4:attack=15:release=140", *a_enc]
        else:
            cmd += ["-an"]
        cmd += [*v_enc, "-movflags", "+faststart", str(clip_path)]

        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, creationflags=_NO_WIN)
        if r.returncode != 0 or not clip_path.exists():
            # Minimal fallback without complex overlays if any external B-roll file failed
            fb_vf = ",".join(p for p in vf_base if not p.startswith("lut3d=") and p != "format=rgba") + ",format=yuv420p"
            fb_cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{s_start:.3f}", "-t", f"{s_dur:.3f}", "-i", str(src), "-vf", fb_vf, *v_enc]
            fb_cmd += [*a_enc] if has_audio else ["-an"]
            fb_cmd += ["-movflags", "+faststart", str(clip_path)]
            subprocess.run(fb_cmd, capture_output=True, text=True, timeout=240, check=True, creationflags=_NO_WIN)

        mid_t = min(max(0.15, s_dur * 0.42), max(0.15, s_dur - 0.15))
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{mid_t:.2f}", "-i", str(clip_path), "-frames:v", "1",
            "-vf", "scale=480:-2:flags=lanczos", "-q:v", "4", str(thumb_path),
        ], capture_output=True, timeout=15, creationflags=_NO_WIN)

        clip_paths.append(clip_path)
        scenes_meta.append({
            "index": num,
            "role": role,
            "script_text": sc_script[:160],
            "callout": callout_txt,
            "start_sec": round(s_start, 2),
            "end_sec": round(s_end, 2),
            "duration_sec": round(s_dur, 2),
            "zoom": round(zoom, 2),
            "framing": framing,
            "cap_style": sc_cap_style,
            "cap_place": sc_cap_place,
            "cam_style": sc_cam_style,
            "transition_in": tx_in,
            "broll": sc_broll,
            "broll_reason": broll_reason,
            "elements": sc_elements,
            "clip_rel": clip_path.relative_to(ROOT).as_posix() if ROOT in clip_path.resolve().parents else str(clip_path),
            "thumb_rel": thumb_path.relative_to(ROOT).as_posix() if thumb_path.exists() and ROOT in thumb_path.resolve().parents else "",
            "note": f"{role} · {framing}" + (f" · {sc_broll}" if sc_broll else (f" · {callout_txt}" if callout_txt else "")),
        })

    # Step 3: Assemble scenes with real cinema xfade transitions (track exact cut offsets for SFX!)
    if progress_cb:
        progress_cb(62, f"[3/5] Joining {total_n} scenes with cinema transitions...")

    assembled_mp4 = ov_dir / "assembled.mp4"
    cut_times: list[float] = []
    if len(clip_paths) == 1:
        shutil.copy2(str(clip_paths[0]), str(assembled_mp4))
    else:
        has_xfade = any(XFADE_TRANSITIONS.get(t, "") for t in tx_list[1:])
        if not has_xfade or len(clip_paths) > 10:
            cum = 0.0
            for p in clip_paths[:-1]:
                cum += _probe_video(p)["duration"]
                cut_times.append(cum)
            lst = ov_dir / "concat.txt"
            lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clip_paths), encoding="utf-8")
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(lst),
                "-c", "copy", "-movflags", "+faststart", str(assembled_mp4),
            ], capture_output=True, text=True, timeout=180, check=True, creationflags=_NO_WIN)
        else:
            tx_dur = 0.34
            inputs_j: list[str] = []
            durs: list[float] = []
            for p in clip_paths:
                inputs_j += ["-i", str(p)]
                durs.append(_probe_video(p)["duration"])
            fc_j: list[str] = []
            for i in range(len(clip_paths)):
                fc_j.append(f"[{i}:v]fps={fps:.3f},setsar=1,format=yuv420p[v{i}]")
                if has_audio:
                    fc_j.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
            cur_v, cur_a, cum_dur = "v0", "a0", durs[0]
            for i in range(1, len(clip_paths)):
                xf = XFADE_TRANSITIONS.get(tx_list[i], "") or "fade"
                td = min(tx_dur, durs[i - 1] * 0.25, durs[i] * 0.25)
                td = max(0.14, td) if XFADE_TRANSITIONS.get(tx_list[i], "") else 0.05
                offset = max(0.05, cum_dur - td)
                cut_times.append(offset)
                nxt_v = f"vx{i}"
                fc_j.append(f"[{cur_v}][v{i}]xfade=transition={xf}:duration={td:.3f}:offset={offset:.3f}[{nxt_v}]")
                cur_v = nxt_v
                if has_audio:
                    nxt_a = f"ax{i}"
                    fc_j.append(f"[{cur_a}][a{i}]acrossfade=d={td:.3f}:c1=tri:c2=tri[{nxt_a}]")
                    cur_a = nxt_a
                cum_dur = offset + durs[i]
            maps_j = ["-map", f"[{cur_v}]"] + (["-map", f"[{cur_a}]"] if has_audio else [])
            r_xf = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                *inputs_j, "-filter_complex", ";".join(fc_j),
                *maps_j, *v_enc, *(a_enc if has_audio else ["-an"]),
                "-movflags", "+faststart", str(assembled_mp4),
            ], capture_output=True, text=True, timeout=360, creationflags=_NO_WIN)
            if r_xf.returncode != 0 or not assembled_mp4.exists():
                lst = ov_dir / "concat.txt"
                lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clip_paths), encoding="utf-8")
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(assembled_mp4),
                ], capture_output=True, text=True, timeout=180, check=True, creationflags=_NO_WIN)

    asm_info = _probe_video(assembled_mp4)
    asm_dur = asm_info["duration"]

    # Step 4: Reuse the Step 1 transcript (already loaded!) to build modern animated .ass captions
    ass_path: Path | None = None
    cap_groups = 0
    if use_captions and has_audio:
        if progress_cb:
            progress_cb(72, "[4/5] Building animated captions from script...")
        if cached_tr_json and cached_tr_json.exists():
            try:
                sys.path.insert(0, str(SRC / "graphics"))
                from captions_builder import build_html, write_dynamic_ass
                aspect = "9:16" if even_h > even_w else ("1:1" if abs(even_h - even_w) < 100 else "16:9")
                res = "4k" if max(even_w, even_h) >= 2500 else "1080p"
                ass_out = ov_dir / "captions_auto.ass"
                html_out = ov_dir / "captions_auto.html"
                if auto_mix_on and len(scene_mix_timed) >= 2:
                    cap_groups = write_dynamic_ass(cached_tr_json, ass_out, scene_mix_timed, even_w, even_h, accent_hex, face_box)
                    if ass_out.exists() and cap_groups > 0:
                        ass_path = ass_out
                        tools_used.append("Dynamic Auto Multi-Mix")
                else:
                    c_info = build_html(
                        str(cached_tr_json), str(html_out), "captions-auto",
                        accent_hex, "#60a5fa", [], None, eff_cap_style, res, aspect, None, ass_out,
                        placement_cfg=placement_cfg,
                    )
                    if ass_out.exists() and c_info.get("groups", 0) > 0:
                        ass_path = ass_out
                        cap_groups = int(c_info.get("groups", 0))
            except Exception:
                ass_path, cap_groups = None, 0
        else:
            ass_path, cap_groups = _maybe_build_captions_ass(assembled_mp4, analysis_dir, ov_dir, even_w, even_h, accent_hex, eff_cap_style)

    # Step 5: Real RNNoise neural voice repair FIRST + music & transition foley SFX with sidechain ducking!
    audio_master: Path | None = None
    sfx_count = 0
    if has_audio:
        if progress_cb:
            progress_cb(78, "[4/5] Repairing voice (RNNoise) & mixing music + SFX...")
        voice_wav = ov_dir / "voice_repaired.wav"
        rep_ok, rep_eng = toolchain_runner.repair_voice_with_rnnoise(assembled_mp4, voice_wav)
        if rep_ok:
            tools_used.append(rep_eng)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(assembled_mp4), "-vn", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(voice_wav),
            ], capture_output=True, timeout=60, creationflags=_NO_WIN)
        cues: list[dict[str, Any]] = []
        if use_sfx:
            hook_sfx = _pick_sfx("none", is_hook=True)
            if hook_sfx:
                cues.append({"at": 0.08, "file": str(hook_sfx), "volume": 0.24, "max_duration": 1.2})
            for i_ct, ct in enumerate(cut_times):
                tx_nm = tx_list[i_ct + 1] if (i_ct + 1) < len(tx_list) else "dissolve"
                sxp = _pick_sfx(tx_nm, is_hook=False)
                if sxp:
                    cues.append({"at": max(0.0, ct - 0.12), "file": str(sxp), "volume": 0.26, "max_duration": 1.1})
            sfx_count = len(cues)
        if voice_wav.exists() and (music_path or cues):
            try:
                sys.path.insert(0, str(SRC / "audio"))
                from sfx_mixer import build_mix
                mixed_wav = ov_dir / "audio_master.wav"
                build_mix(
                    str(voice_wav),
                    str(music_path) if music_path else "",
                    cues,
                    asm_dur,
                    str(mixed_wav),
                    music_vol=0.19,
                    music_tail_start=max(1.0, asm_dur - 4.5),
                )
                if mixed_wav.exists() and mixed_wav.stat().st_size > 1000:
                    audio_master = mixed_wav
                    tools_used.append("sfx_mixer")
            except Exception:
                audio_master = voice_wav if rep_ok else None
        elif rep_ok:
            audio_master = voice_wav

    # Optional spatial hook text (behind_actor 3D depth mask OR 4K curved arc PNG!)
    # Trigger whenever explicitly requested OR assigned by Dynamic Auto Multi-Mix!
    curved_png: Path | None = None
    curved_slot = next((m for m in scene_mix_timed if m.get("caption_placement") in ("curved_arc", "curved_under")), None)
    curved_mode = eff_cap_place if eff_cap_place in ("curved_arc", "curved_under") else (str(curved_slot.get("caption_placement")) if curved_slot else "")
    curved_st = 0.0 if eff_cap_place in ("curved_arc", "curved_under") else (float(curved_slot.get("start", 0.0)) if curved_slot else 0.0)
    curved_end = min(asm_dur, curved_st + 3.8)
    hook_label = (episode_title or (scenes_meta[0]["role"] if scenes_meta else "") or "WATCH THIS").strip()
    if curved_mode in ("curved_arc", "curved_under"):
        curved_cand = ov_dir / "curved_hook.png"
        y_cf = (face_box["y"] - 0.06) if (face_box and curved_mode == "curved_arc") else (0.72 if curved_mode == "curved_under" else 0.18)
        y_cf = max(0.10, min(0.80, y_cf))
        curved_png = spatial_captions.render_curved_arc_png(
            hook_label, curved_cand, even_w, even_h,
            accent_hex=accent_hex,
            invert=(curved_mode == "curved_under"),
            y_center_frac=y_cf,
            outline_only=(eff_cap_style == "outline_ghost"),
        )
        if curved_png:
            elements_added.append(f"Curved Arc ({curved_mode})")
            tools_used.append("spatial_captions (curved)")

    # Final single clean pass: burn progress bar + curved arc + animated .ass captions + mux mastered ducked audio!
    if progress_cb:
        progress_cb(84, "[5/5] Mastering video with captions, spatial layers & mixed audio...")

    need_v_reencode = bool(use_bar or (ass_path and ass_path.exists()) or curved_png)
    final_cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(assembled_mp4)]
    if audio_master:
        final_cmd += ["-i", str(audio_master)]
    if curved_png:
        final_cmd += ["-loop", "1", "-i", str(curved_png)]

    if need_v_reencode:
        vf_final: list[str] = []
        if ass_path and ass_path.exists():
            vf_final.append(f"ass=filename='{_esc_filter_path(ass_path)}'")
        bar_h = max(4, int(round(scale_base * 0.0055)))
        if use_bar or curved_png:
            base_chain = ",".join(vf_final) if vf_final else "null"
            fc_parts: list[str] = [f"[0:v]{base_chain}[vb]"]
            cur_tag = "[vb]"
            if curved_png:
                c_idx = 2 if audio_master else 1
                fc_parts.append(f"[{c_idx}:v]format=rgba,fade=t=in:st={curved_st:.2f}:d=0.3:alpha=1,fade=t=out:st={max(curved_st+0.4, curved_end-0.4):.2f}:d=0.4:alpha=1[cv]")
                fc_parts.append(f"{cur_tag}[cv]overlay=0:0:enable='between(t,{curved_st:.2f},{curved_end:.2f})':shortest=1[vcv]")
                cur_tag = "[vcv]"
            if use_bar:
                # Per-frame animated progress bar (drawbox cannot evaluate `t` in width on modern FFmpeg!)
                bar_col = accent_hex if accent_hex.startswith("#") else f"#{accent_hex}"
                fc_parts.append(f"color=c={bar_col}@0.95:s={even_w}x{bar_h}:r={fps:.3f}:d={max(0.5, asm_dur):.2f}[pbar]")
                fc_parts.append(f"{cur_tag}[pbar]overlay=x='-w+(w*t/{max(0.5, asm_dur):.2f})':y=0:shortest=1[vbar]")
                cur_tag = "[vbar]"
                elements_added.append("Animated Progress Bar")
            fc_parts.append(f"{cur_tag}format=yuv420p[vout]")
            final_cmd += ["-filter_complex", ";".join(fc_parts), "-map", "[vout]", *v_enc]
        else:
            vf_final.append("format=yuv420p")
            final_cmd += ["-vf", ",".join(vf_final), *v_enc, "-map", "0:v"]
    else:
        final_cmd += ["-c:v", "copy", "-map", "0:v"]

    if audio_master:
        final_cmd += ["-map", "1:a", "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11", *a_enc]
    elif has_audio:
        final_cmd += ["-map", "0:a", "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11", *a_enc]
    else:
        final_cmd += ["-an"]

    final_cmd += ["-movflags", "+faststart", str(clean_out)]
    r_fin = subprocess.run(final_cmd, capture_output=True, text=True, timeout=360, creationflags=_NO_WIN)
    if r_fin.returncode != 0 or not clean_out.exists():
        print(f"FINAL_PASS_WARN (fallback to assembled video + loudnorm): {(r_fin.stderr or '')[-400:]}", file=sys.stderr)
        fb_fin = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(assembled_mp4)]
        if audio_master:
            fb_fin += ["-i", str(audio_master), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11", *a_enc]
        elif has_audio:
            fb_fin += ["-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11", *a_enc]
        else:
            fb_fin += ["-c:v", "copy", "-an"]
        fb_fin += ["-movflags", "+faststart", str(clean_out)]
        r_fb = subprocess.run(fb_fin, capture_output=True, text=True, timeout=180, creationflags=_NO_WIN)
        if r_fb.returncode != 0 or not clean_out.exists():
            shutil.copy2(str(assembled_mp4), str(clean_out))

    # Optional 3D Behind-the-Actor composite on the opening hook (fast half-res rembg ONNX!)
    if eff_cap_place == "behind_actor":
        if progress_cb:
            progress_cb(88, "[5/5] Compositing 3D Behind-the-Actor hook text (rembg ONNX)...")
        ba_out = ov_dir / "behind_actor_final.mp4"
        ba_ok, ba_msg = spatial_captions.composite_behind_actor_hook(
            clean_out, ba_out, hook_label, ov_dir,
            accent_hex=accent_hex,
            outline_only=(eff_cap_style == "outline_ghost"),
            hook_sec=3.2,
        )
        if ba_ok and ba_out.exists():
            ba_out.replace(clean_out)
            elements_added.append("Behind-Actor 3D Text")
            tools_used.append(ba_msg)

    # Clean heavy internal overlays dir (keep scene_XX.mp4, scene_XX.jpg & scenes_manifest.json!)
    shutil.rmtree(ov_dir, ignore_errors=True)

    final_info = _probe_video(clean_out)
    avg_sec = round(sum(s["duration_sec"] for s in scenes_meta) / max(1, len(scenes_meta)), 1)
    txs_used = sorted({t for t in tx_list[1:] if t and t != "none"})

    if ass_path and cap_groups > 0:
        tools_used.append("captions_builder")
    if plan_engine.startswith("ai:"):
        tools_used.insert(0, plan_engine.replace("ai:", "AI "))
    if shutil.which("blender") and "3d" not in (prompt or "").lower():
        tools_skipped.append("Blender 5.3 (only on '3D' prompts)")
    if shutil.which("hyperframes") and "hyperframes" not in (prompt or "").lower():
        tools_skipped.append("HyperFrames (only on 'motion graphics' prompts)")

    mix_caps = sorted({m["caption_style"] for m in scene_mix_timed})
    mix_places = sorted({m["caption_placement"] for m in scene_mix_timed})
    mix_cams = sorted({m["camera_style"] for m in scene_mix_timed})
    creative_applied = {
        "plan_engine": plan_engine,
        "tools_used": tools_used,
        "tools_skipped": tools_skipped,
        "music_bpm": music_bpm,
        "script_segments": len(script_segs),
        "music_track": music_path.name if (music_path and audio_master) else "",
        "sfx_count": sfx_count if audio_master else 0,
        "broll_used": broll_used,
        "elements_added": elements_added,
        "captions_style": (", ".join(mix_caps) if (auto_mix_on and len(mix_caps) > 1) else (eff_cap_style if (ass_path and cap_groups > 0) else "")),
        "captions_placement": (", ".join(mix_places) if (auto_mix_on and len(mix_places) > 1) else eff_cap_place),
        "captions_groups": cap_groups,
        "camera_style": (", ".join(mix_cams) if (auto_mix_on and len(mix_cams) > 1) else eff_cam_style),
        "dynamic_auto_mix": bool(auto_mix_on),
        "progress_bar": use_bar,
        "lut": eff_lut.name if eff_lut else "",
        "transitions_used": txs_used,
        "prompt_overrides": directives["overrides"],
    }

    manifest = {
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "source_rel": src.resolve().relative_to(ROOT.resolve()).as_posix() if ROOT.resolve() in src.resolve().parents else str(src),
        "clean_rel": clean_out.resolve().relative_to(ROOT.resolve()).as_posix() if ROOT.resolve() in clean_out.resolve().parents else str(clean_out),
        "prompt": prompt,
        "method": method,
        "pacing": eff_pacing,
        "transition_style": eff_tx,
        "lut": eff_lut.name if eff_lut else "",
        "clarity": round(cas_val, 2),
        "target_lufs": target_lufs,
        "scene_count": len(scenes_meta),
        "avg_sec": avg_sec,
        "resolution": f"{final_info['width']}x{final_info['height']}",
        "fps": final_info["fps"],
        "total_duration": round(final_info["duration"], 2),
        "transitions_used": txs_used,
        "creative_applied": creative_applied,
        "scenes": scenes_meta,
    }
    manifest_path = scenes_dir / "scenes_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest["manifest_rel"] = manifest_path.resolve().relative_to(ROOT.resolve()).as_posix() if ROOT.resolve() in manifest_path.resolve().parents else str(manifest_path)
    print(f"SCENES_OK: {len(scenes_meta)} scene(s) ({method}) | music={creative_applied['music_track']} sfx={sfx_count} broll={len(broll_used)} caps={cap_groups} -> {clean_out}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Build prompt-driven multi-scene edit with images, elements, music, captions & transitions")
    ap.add_argument("--input", required=True)
    ap.add_argument("--scenes-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--pacing", default="auto")
    ap.add_argument("--transition", default="auto")
    ap.add_argument("--music", default="auto")
    ap.add_argument("--lut", default="")
    ap.add_argument("--clarity", type=float, default=0.14)
    ap.add_argument("--fix-exposure", action="store_true")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--title", default="")
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--client-dir", default="")
    ap.add_argument("--ep-raw-dir", default="")
    ap.add_argument("--no-split", action="store_true")
    ap.add_argument("--no-elements", action="store_true")
    ap.add_argument("--no-broll", action="store_true")
    ap.add_argument("--no-sfx", action="store_true")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-bar", action="store_true")
    args = ap.parse_args()

    build_multi_scene_edit(
        Path(args.input),
        Path(args.scenes_dir),
        Path(args.out),
        prompt=args.prompt,
        pacing=args.pacing,
        transition_style=args.transition,
        music_mode=args.music,
        lut_path=Path(args.lut) if args.lut else None,
        clarity=args.clarity,
        fix_exposure=args.fix_exposure,
        target_lufs=args.target_lufs,
        enable_split=not args.no_split,
        enable_elements=not args.no_elements,
        enable_broll=not args.no_broll,
        enable_sfx=not args.no_sfx,
        enable_captions=not args.no_captions,
        enable_progress_bar=not args.no_bar,
        episode_title=args.title,
        accent_hex=args.accent,
        client_dir=Path(args.client_dir) if args.client_dir else None,
        ep_raw_dir=Path(args.ep_raw_dir) if args.ep_raw_dir else None,
    )


if __name__ == "__main__":
    main()
