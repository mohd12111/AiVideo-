#!/usr/bin/env python3
"""
Open Video Studio v8.1.0 — Bespoke Expert Director (Unlimited Motion & Typography).

Eliminates the "AI template ceiling" (fixed dropdowns of 15 captions / 7 crops / 18 xfades)
by scaffolding a fully editable, frame-deterministic HyperFrames + GSAP project for ANY video:
  - Native resolution & FPS preserved (light exposure/LUT/CAS grade, grain=0)
  - RNNoise neural voice repair + BPM-aware ducked music + SFX cues at target LUFS
  - YuNet face-box anchor + top-edge logo headroom protection
  - Word-level Whisper timestamps mapped into editable per-word HTML/CSS/GSAP captions
  - Bespoke editable SVG/HTML/GSAP layers for motion elements, diagrams, lower-thirds & end cards
  - Custom CSS/SVG/GSAP optical transitions layered over cut beats
  - Unlimited GSAP camera choreography (scale, parallax x/y, micro-tilt, eased resets)
  - DIRECTOR_BRIEF.md handoff for AI coding agents (Antigravity, Claude Code, Cursor, Copilot)
    to invent brand-new custom animations, diagrams, typography & transitions per video!

Subcommands:
  create   Scaffold a versioned editable HyperFrames studio project from any raw video
  render   Check, render (1080p/4K), version, watermark (preview), and build QA contact sheet

Usage:
  python ovs.py blueprint --video clients/acme/01_raw_uploads/ep01/raw.mp4 --prompt "Cinema explainer"
  python ovs.py studio-render --project clients/acme/02_auto_workspace/project_scenes/ep01/raw_v1_studio --mode preview
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
LUTS_DIR = ROOT / "assets" / "luts"
MUSIC_DIR = ROOT / "assets" / "audio" / "music"
SFX_DIR = ROOT / "assets" / "audio" / "sfx"
_NO_WIN = 0x08000000 if os.name == "nt" else 0

sys.path.insert(0, str(SRC / "core"))
sys.path.insert(0, str(SRC / "planning"))
sys.path.insert(0, str(SRC / "qc"))
sys.path.insert(0, str(SRC / "graphics"))
sys.path.insert(0, str(SRC / "agency"))
sys.path.insert(0, str(SRC / "audio"))

import brand_kit  # noqa: E402
import cinematography_qa  # noqa: E402
from paths import resolve_project  # noqa: E402
import scene_builder  # noqa: E402
import spatial_captions  # noqa: E402
import style_learner  # noqa: E402
import toolchain_runner  # noqa: E402
import versioning  # noqa: E402
import vision_reviewer  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _infer_client_episode(video_path: Path) -> tuple[str, str]:
    try:
        rel = video_path.resolve().relative_to((ROOT / "clients").resolve())
        parts = rel.parts
        client = parts[0] if parts else "default_client"
        if len(parts) >= 4 and parts[1] in ("01_raw_uploads", "03_final_deliveries"):
            return client, parts[2]
        if len(parts) >= 5 and parts[1] == "02_auto_workspace":
            return client, parts[3]
        return client, video_path.parent.name
    except Exception:
        return "default_client", video_path.parent.name or "episode_01"


def _readable_hex(hx: str, fallback: str = "#f5c96a") -> str:
    """Lift overly dark brand accents so text/strokes stay legible on dark glass."""
    h = (hx or "").strip().lstrip("#")
    if len(h) != 6:
        return fallback
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return fallback
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    if lum < 0.45:
        mix = min(0.55, (0.52 - lum) * 1.15)
        r = int(round(r + (255 - r) * mix))
        g = int(round(g + (255 - g) * mix))
        b = int(round(b + (255 - b) * mix))
    return f"#{r:02x}{g:02x}{b:02x}"


def _detect_top_edge_badge(video_path: Path, sample_sec: float = 1.5) -> bool:
    """Detect if raw footage likely has a burned-in bright badge/logo in the top 7% band."""
    try:
        import cv2
        import numpy as np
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
        # Bright crisp pill + high edge contrast inside top center band
        edges = cv2.Canny(gray, 80, 180)
        bright_frac = float((gray > 225).mean())
        edge_frac = float((edges > 0).mean())
        return bright_frac > 0.22 and edge_frac > 0.025
    except Exception:
        return False


def _esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def _logical_stage(src_w: int, src_h: int) -> tuple[int, int, str]:
    if src_h > src_w:
        return 1080, 1920, "9:16"
    if abs(src_h - src_w) < 120:
        return 1080, 1080, "1:1"
    return 1920, 1080, "16:9"


def _chunk_caption_beats(segs: list[dict[str, Any]], max_words: int = 3) -> list[dict[str, Any]]:
    """Convert Whisper word timings into tight 2–4 word kinetic caption beats."""
    words: list[dict[str, Any]] = []
    for s in segs:
        for wd in (s.get("words") or []):
            txt = str(wd.get("word") or "").strip()
            if txt:
                words.append({
                    "word": txt,
                    "start": round(float(wd["start"]), 3),
                    "end": round(float(wd["end"]), 3),
                })
    if not words:
        return []
    groups: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            prev_end = cur[-1]["word"].endswith((".", "?", "!"))
            if len(cur) >= max_words or gap >= 0.30 or prev_end:
                st = cur[0]["start"]
                en = max(st + 0.32, cur[-1]["end"] + 0.12)
                groups.append({"start": round(st, 3), "end": round(en, 3), "words": cur})
                cur = []
        cur.append(w)
    if cur:
        st = cur[0]["start"]
        en = max(st + 0.32, cur[-1]["end"] + 0.18)
        groups.append({"start": round(st, 3), "end": round(en, 3), "words": cur})
    # Ensure no two overlapping caption clips share the same lane
    for i in range(len(groups) - 1):
        if groups[i]["end"] > groups[i + 1]["start"] - 0.02:
            groups[i]["end"] = round(max(groups[i]["start"] + 0.18, groups[i + 1]["start"] - 0.02), 3)
    return groups


def _split_script_beats(segs: list[dict[str, Any]], total_dur: float) -> list[dict[str, Any]]:
    """Build meaningful narrative beats directly from Whisper segments (or even pacing fallback)."""
    if not segs:
        n = max(2, min(6, int(round(total_dur / 6.0))))
        step = total_dur / n
        return [
            {
                "index": i + 1,
                "start": round(i * step, 2),
                "end": round(min(total_dur, (i + 1) * step), 2),
                "title": "Opening Hook" if i == 0 else ("Closing CTA" if i == n - 1 else f"Beat {i + 1}"),
                "text": "",
                "callout": "",
            }
            for i in range(n)
        ]

    # Merge tiny segments (<3.2s) unless hook or final CTA, target 4–9s editorial beats
    merged: list[dict[str, Any]] = []
    for seg in segs:
        txt = str(seg.get("text") or "").strip()
        st = round(float(seg.get("start") or 0.0), 2)
        en = round(min(total_dur, float(seg.get("end") or total_dur)), 2)
        if not txt or en - st < 0.25:
            continue
        if merged and (merged[-1]["end"] - merged[-1]["start"] < 3.8 or en - st < 2.2) and (en - merged[-1]["start"] < 9.5):
            merged[-1]["end"] = en
            merged[-1]["text"] = (merged[-1]["text"] + " " + txt).strip()
        else:
            merged.append({"start": st, "end": en, "text": txt})
    if not merged:
        return _split_script_beats([], total_dur)
    # Cover cleanly to start/end
    merged[0]["start"] = 0.0
    merged[-1]["end"] = round(total_dur, 2)
    out: list[dict[str, Any]] = []
    for i, b in enumerate(merged):
        fb = "Opening Hook" if i == 0 else ("Closing CTA" if i == len(merged) - 1 else f"Key Point {i}")
        title, callout = scene_builder._extract_script_headline(b["text"], fb)
        out.append({
            "index": i + 1,
            "start": round(b["start"], 2),
            "end": round(b["end"], 2),
            "title": title,
            "text": b["text"],
            "callout": callout,
        })
    return out


# ---------------------------------------------------------------------------
# HTML / CSS / SVG / GSAP Template Generators (100% Editable, Unlimited Craft)
# ---------------------------------------------------------------------------
def _build_index_html(
    *,
    title: str,
    brand_name: str,
    accent_hex: str,
    accent_soft_hex: str,
    stage_w: int,
    stage_h: int,
    video_dur: float,
    endcard_dur: float,
    beats: list[dict[str, Any]],
    face_box: dict[str, float] | None,
    protect_top: bool,
    has_audio: bool,
    has_endcard: bool,
    focus_anchor: dict[str, float] | None = None,
) -> str:
    total_dur = round(video_dur + (endcard_dur if has_endcard else 0.0), 2)
    if focus_anchor and "x" in focus_anchor and "y" in focus_anchor:
        ox_pct = int(round(max(0.0, min(1.0, float(focus_anchor["x"]))) * 100))
        oy_pct = 0 if protect_top else int(round(max(0.0, min(1.0, float(focus_anchor["y"]))) * 100))
    else:
        ox_pct = int(round((face_box["cx"] if face_box else 0.5) * 100))
        # If raw footage has a burned-in top badge, anchor zoom at y=0% so logo NEVER crops!
        oy_pct = 0 if protect_top else int(round((face_box["y"] if face_box else 0.36) * 100))

    # Build bespoke per-beat camera choreography (GSAP timeline — unlimited moves!)
    cam_lines: list[str] = []
    for i, b in enumerate(beats):
        st, en = b["start"], b["end"]
        d = max(0.6, round(en - st, 2))
        plan_cam = b.get("camera") if isinstance(b.get("camera"), dict) else {}
        cam_style = str(plan_cam.get("style") or "")
        z_to = float(plan_cam.get("zoom_to") or 0.0)
        b_anc = plan_cam.get("focus_anchor") if isinstance(plan_cam.get("focus_anchor"), dict) else None
        b_ox = int(round(float(b_anc["x"]) * 100)) if b_anc and "x" in b_anc else ox_pct
        b_oy = 0 if protect_top else (int(round(float(b_anc["y"]) * 100)) if b_anc and "y" in b_anc else oy_pct)
        if cam_style == "calm_tripod":
            cam_lines.append(
                f'      // Beat {i+1} (Locked Tripod): zero digital crop for max native sharpness\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.0, x: 0, y: 0, transformOrigin: "{b_ox}% {b_oy}%", duration: 0.25, ease: "power2.out", overwrite: "auto" }}, {st:.2f});'
            )
            continue
        if i == 0:
            # Fast snap-hook push + subtle settle (ends 0.08s early so beat 2 never overlaps!)
            hook_in = min(1.15, d * 0.35)
            hook_hold = max(0.3, d - hook_in - 0.08)
            z_hook = round(z_to, 3) if z_to > 1.0 else 1.065
            cam_lines.append(
                f'      // Beat {i+1} (Hook): exponential snap push-in anchored at ({b_ox}%, {b_oy}%)\n'
                f'      mainTl.fromTo("#vid-main", {{ scale: 1.0, x: 0, y: 0, transformOrigin: "{b_ox}% {b_oy}%" }}, '
                f'{{ scale: {z_hook:.3f}, x: 0, y: 0, duration: {hook_in:.2f}, ease: "power3.out" }}, {st:.2f});\n'
                f'      mainTl.to("#vid-main", {{ scale: {z_hook + 0.013:.3f}, duration: {hook_hold:.2f}, ease: "none" }}, {st + hook_in:.2f});'
            )
        elif i == len(beats) - 1:
            # Clean wide reset + slow confident close
            cam_lines.append(
                f'      // Beat {i+1} (Closing): crisp wide settle into end card\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.01, x: 0, duration: 0.36, ease: "power2.out", overwrite: "auto" }}, {st:.2f});\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.045, duration: {max(0.4, d - 0.40):.2f}, ease: "sine.inOut" }}, {st + 0.36:.2f});'
            )
        elif i % 3 == 1:
            # Subtle left parallax drift
            dx = int(plan_cam.get("drift_x")) if "drift_x" in plan_cam else (-8 if stage_w >= 1080 else -4)
            z_mid = round(z_to, 3) if z_to > 1.0 else 1.072
            cam_lines.append(
                f'      // Beat {i+1}: reset + left parallax drift\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.022, x: {dx//2}, transformOrigin: "{b_ox}% {b_oy}%", duration: 0.32, ease: "power2.out", overwrite: "auto" }}, {st:.2f});\n'
                f'      mainTl.to("#vid-main", {{ scale: {z_mid:.3f}, x: {dx}, duration: {max(0.4, d - 0.40):.2f}, ease: "sine.inOut" }}, {st + 0.32:.2f});'
            )
        elif i % 3 == 2:
            # Counter-shift right parallax drift
            dx = int(plan_cam.get("drift_x")) if "drift_x" in plan_cam else (8 if stage_w >= 1080 else 4)
            z_mid = round(z_to, 3) if z_to > 1.0 else 1.076
            cam_lines.append(
                f'      // Beat {i+1}: counter-shift right parallax drift\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.026, x: {dx//2}, transformOrigin: "{b_ox}% {b_oy}%", duration: 0.32, ease: "power2.out", overwrite: "auto" }}, {st:.2f});\n'
                f'      mainTl.to("#vid-main", {{ scale: {z_mid:.3f}, x: {dx}, duration: {max(0.4, d - 0.40):.2f}, ease: "sine.inOut" }}, {st + 0.32:.2f});'
            )
        else:
            # Wide breather reset + slow documentary dolly
            z_mid = round(z_to, 3) if z_to > 1.0 else 1.048
            cam_lines.append(
                f'      // Beat {i+1}: wide reset + gentle dolly push\n'
                f'      mainTl.to("#vid-main", {{ scale: 1.008, x: 0, transformOrigin: "{b_ox}% {b_oy}%", duration: 0.34, ease: "power2.out", overwrite: "auto" }}, {st:.2f});\n'
                f'      mainTl.to("#vid-main", {{ scale: {z_mid:.3f}, duration: {max(0.4, d - 0.42):.2f}, ease: "power1.inOut" }}, {st + 0.34:.2f});'
            )

    audio_tag = (
        f'      <audio id="audio-master" class="clip" src="assets/audio/audio_master.wav" '
        f'data-start="0" data-duration="{total_dur:.2f}" data-track-index="5" data-volume="1"></audio>\n'
        if has_audio else ""
    )
    endcard_tag = (
        f'      <div id="endcard" class="overlay-host" data-composition-id="endcard" '
        f'data-composition-src="compositions/endcard.html" data-start="{video_dur:.2f}" '
        f'data-duration="{endcard_dur:.2f}" data-track-index="2" data-track-kind="graphics" '
        f'data-width="{stage_w}" data-height="{stage_h}"></div>\n'
        if has_endcard else ""
    )
    vars_json = json.dumps([
        {"id": "brandName", "type": "string", "label": "Brand Name", "default": brand_name},
        {"id": "accent", "type": "color", "label": "Brand Accent", "default": accent_hex},
        {"id": "accentSoft", "type": "color", "label": "Readable Accent", "default": accent_soft_hex},
    ])

    return f"""<!DOCTYPE html>
<html lang="en" data-composition-variables='{vars_json}'>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{html.escape(title)}</title>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; }}
      html, body {{
        width: {stage_w}px; height: {stage_h}px; overflow: hidden;
        background: #0b0e14; font-family: "Inter", sans-serif;
      }}
      #root {{
        position: relative; width: {stage_w}px; height: {stage_h}px;
        overflow: hidden; background: #0b0e14;
      }}
      .bg-fill {{ position: absolute; inset: 0; background: #0b0e14; z-index: 0; }}
      .base-video {{
        position: absolute; left: 0; top: 0;
        width: {stage_w}px; height: {stage_h}px; object-fit: cover; z-index: 1;
      }}
      .overlay-host {{ position: absolute; inset: 0; z-index: 2; pointer-events: none; }}
      .tx-host {{ position: absolute; inset: 0; z-index: 4; pointer-events: none; }}
      .captions-host {{ position: absolute; inset: 0; z-index: 5; pointer-events: none; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total_dur:.2f}" data-width="{stage_w}" data-height="{stage_h}">
      <div class="bg-fill"></div>

      <!-- Track 1: Native Graded Footage (grain=0, source FPS preserved) -->
      <video id="vid-main" class="clip base-video" src="assets/video/base_graded.mp4" data-start="0" data-duration="{video_dur:.2f}" data-track-index="1" muted playsinline></video>

      <!-- Track 2: Bespoke Motion Elements, Diagrams, Lower-Thirds & End Card -->
      <div id="motion-elements" class="overlay-host" data-composition-id="motion-elements" data-composition-src="compositions/motion_elements.html" data-start="0" data-duration="{video_dur:.2f}" data-track-index="2" data-track-kind="graphics" data-width="{stage_w}" data-height="{stage_h}"></div>
{endcard_tag}
      <!-- Track 3: Custom Optical Transitions (light leaks, irises, whips, shutters) -->
      <div id="transitions" class="tx-host" data-composition-id="transitions" data-composition-src="compositions/transitions.html" data-start="0" data-duration="{total_dur:.2f}" data-track-index="3" data-track-kind="graphics" data-width="{stage_w}" data-height="{stage_h}"></div>

      <!-- Track 4: Bespoke Per-Word Kinetic Captions (HTML/CSS/SVG/GSAP — unlimited styles!) -->
      <div id="captions" class="captions-host" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{video_dur:.2f}" data-track-index="4" data-track-kind="captions" data-width="{stage_w}" data-height="{stage_h}"></div>

      <!-- Track 5: Broadcast Mastered Audio (RNNoise + BPM ducked music + SFX) -->
{audio_tag}    </div>

    <script>
      const mainTl = gsap.timeline({{ paused: true }});
{chr(10).join(cam_lines)}
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = mainTl;
    </script>
  </body>
</html>
"""


def _pick_suited_caption_mode(prompt: str) -> str:
    """Choose ONE cohesive caption design family suited to the video's tone & brand."""
    pl = (prompt or "").lower()
    if any(k in pl for k in ("hormozi", "mrbeast", "beast", "high energy", "viral")):
        return "mode-pop"
    if any(k in pl for k in ("luxury", "editorial", "magazine", "cinema", "documentary", "story")):
        return "mode-editorial"
    if any(k in pl for k in ("industrial", "engineering", "technical", "manufacturing", "b2b")):
        return "mode-underline"
    if any(k in pl for k in ("side", "column", "stack")):
        return "mode-stack"
    return "mode-glass"


def _build_captions_html(
    groups: list[dict[str, Any]],
    beats: list[dict[str, Any]],
    *,
    stage_w: int,
    stage_h: int,
    video_dur: float,
    accent_soft: str,
    face_box: dict[str, float] | None,
    prompt: str = "",
    mode_override: str = "",
    want_multi_override: bool | None = None,
    ease_override: str = "",
) -> str:
    """
    Generate ONE cohesive, brand-suited kinetic HTML/CSS/GSAP caption system
    (human-editor rule: never jump between mismatched fonts unless asked!).
    Agents can freely redesign the signature style per video!
    """
    is_vert = stage_h > stage_w
    bottom_px = int(stage_h * (0.27 if is_vert else 0.11))
    chin_px = int(stage_h * min(0.71, max(0.56, ((face_box["y"] + face_box["h"] + 0.10) if face_box else 0.64)))) if is_vert else int(stage_h * 0.84)

    pl = (prompt or "").lower()
    want_multi = bool(want_multi_override) if want_multi_override is not None else any(
        k in pl for k in ("multi caption", "multiple caption", "different caption", "mix caption")
    )
    beat_modes = ["mode-pop", "mode-glass", "mode-editorial", "mode-underline", "mode-stack", "mode-badge"]
    suited_mode = mode_override or _pick_suited_caption_mode(prompt)

    def _beat_idx(t: float) -> int:
        for i, b in enumerate(beats):
            if b["start"] <= t <= b["end"]:
                return i
        return 0

    clips_html: list[str] = []
    tweens: list[str] = []
    for gi, grp in enumerate(groups):
        st, en = grp["start"], grp["end"]
        dur = round(max(0.25, en - st), 3)
        bi = _beat_idx((st + en) * 0.5)
        b_cap = beats[bi].get("captions") if (beats and isinstance(beats[bi].get("captions"), dict)) else {}
        mode = (b_cap.get("bespoke_mode") or beat_modes[bi % len(beat_modes)]) if want_multi else suited_mode
        try:
            import human_realism
            hi_idx = human_realism.pick_meaning_keyword_index([wd["word"] for wd in grp["words"]])
        except Exception:
            hi_idx = max(range(len(grp["words"])), key=lambda k: len(re.sub(r"\W", "", grp["words"][k]["word"])))
        wspans = []
        for wi, wd in enumerate(grp["words"]):
            wtxt = html.escape(wd["word"])
            cls = "cw key" if wi == hi_idx else "cw"
            wid = f"c{gi}_w{wi}"
            wspans.append(f'<span id="{wid}" class="{cls}">{wtxt}</span>')
            rel_t = round(max(st, wd["start"]), 3)
            tw_ease = ease_override or ""
            if mode == "mode-pop":
                tweens.append(f'tl.fromTo("#{wid}", {{ scale: 0.72, y: 12, opacity: 0.0 }}, {{ scale: 1.0, y: 0, opacity: 1.0, duration: 0.16, ease: "{tw_ease or "back.out(2.0)"}" }}, {rel_t:.3f});')
            elif mode == "mode-editorial":
                tweens.append(f'tl.fromTo("#{wid}", {{ y: 18, opacity: 0.0 }}, {{ y: 0, opacity: 1.0, duration: 0.22, ease: "{tw_ease or "power3.out"}" }}, {rel_t:.3f});')
            elif mode == "mode-stack":
                dx = -20 if wi % 2 == 0 else 20
                tweens.append(f'tl.fromTo("#{wid}", {{ x: {dx}, opacity: 0.0 }}, {{ x: 0, opacity: 1.0, duration: 0.18, ease: "{tw_ease or "power3.out"}" }}, {rel_t:.3f});')
            else:
                tweens.append(f'tl.fromTo("#{wid}", {{ y: 8, opacity: 0.35 }}, {{ y: 0, opacity: 1.0, duration: 0.14, ease: "{tw_ease or "power2.out"}" }}, {rel_t:.3f});')

        inner_id = f"ci_{gi}"
        clips_html.append(
            f'      <div id="cap_{gi}" class="clip cap-slot {mode}" data-start="{st:.3f}" data-duration="{dur:.3f}" data-track-index="1" data-layout-allow-overlap>\n'
            f'        <div id="{inner_id}" class="cap-box">{" ".join(wspans)}</div>\n'
            f'      </div>'
        )
        tweens.append(f'tl.fromTo("#{inner_id}", {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.14, ease: "power2.out" }}, {st:.3f});')
        tweens.append(f'tl.to("#{inner_id}", {{ opacity: 0, y: -8, duration: 0.10, ease: "power2.in" }}, {max(st + 0.14, en - 0.11):.3f});')

    return f"""<template>
  <style>
    #root {{ position: relative; width: {stage_w}px; height: {stage_h}px; overflow: hidden; pointer-events: none; }}
    .cap-slot {{
      position: absolute; left: 6%; right: 6%; bottom: {bottom_px}px;
      display: flex; justify-content: center; align-items: flex-end;
    }}
    .cap-box {{
      display: inline-flex; flex-wrap: wrap; justify-content: center; align-items: baseline;
      gap: 0.24em; text-align: center; line-height: 1.12;
      font-family: "Inter", sans-serif; color: #ffffff;
    }}
    .cw {{ display: inline-block; }}

    /* Mode 1: High-Impact Hook Pop (thick crisp outline + bright highlight) */
    .mode-pop .cap-box {{
      font-size: {64 if is_vert else 56}px; font-weight: 900; text-transform: uppercase; letter-spacing: -0.025em;
      text-shadow: 0 5px 0 rgba(0,0,0,0.92), 0 0 18px rgba(0,0,0,0.75);
      -webkit-text-stroke: 2.5px rgba(8,10,14,0.95); paint-order: stroke fill;
    }}
    .mode-pop .cw.key {{ color: #facc15; }}

    /* Mode 2: Sleek Frosted Glass Capsule (100% readable over bright clothing or B-roll!) */
    .mode-glass .cap-box {{
      font-size: {46 if is_vert else 42}px; font-weight: 700; letter-spacing: -0.01em;
      background: rgba(11,15,24,0.82); padding: 14px 28px; border-radius: 999px;
      border: 1.5px solid rgba(255,255,255,0.18); box-shadow: 0 12px 34px rgba(0,0,0,0.42);
    }}
    .mode-glass .cw.key {{ color: {accent_soft}; font-weight: 800; }}

    /* Mode 3: Luxury Editorial Serif + Bold Italic Pop */
    .mode-editorial {{ bottom: {max(bottom_px, stage_h - chin_px - 80)}px; }}
    .mode-editorial .cap-box {{
      font-family: "Georgia", serif; font-size: {56 if is_vert else 50}px; font-weight: 600;
      text-shadow: 0 4px 16px rgba(0,0,0,0.92), 0 1px 4px rgba(0,0,0,0.96);
    }}
    .mode-editorial .cw.key {{ color: #f5c96a; font-style: italic; font-weight: 700; }}

    /* Mode 4: Crisp Underline Accent Strip */
    .mode-underline .cap-box {{
      font-size: {50 if is_vert else 44}px; font-weight: 800; letter-spacing: -0.02em;
      background: rgba(8,11,18,0.74); padding: 10px 22px; border-radius: 10px;
      border-bottom: 4px solid {accent_soft}; box-shadow: 0 8px 24px rgba(0,0,0,0.38);
    }}
    .mode-underline .cw.key {{ color: #ffffff; text-decoration: underline; text-decoration-color: {accent_soft}; text-underline-offset: 6px; }}

    /* Mode 5: Asymmetric Vertical Stack (open side / dynamic rhythm) */
    .mode-stack {{ left: 7%; right: 42%; bottom: {int(stage_h * 0.28)}px; justify-content: flex-start; }}
    .mode-stack .cap-box {{
      flex-direction: column; align-items: flex-start; text-align: left; gap: 4px;
      font-size: {58 if is_vert else 48}px; font-weight: 900; text-transform: uppercase; letter-spacing: -0.03em;
      text-shadow: 0 6px 0 rgba(0,0,0,0.90), 0 10px 26px rgba(0,0,0,0.72);
      -webkit-text-stroke: 2px rgba(8,10,14,0.92); paint-order: stroke fill;
    }}
    .mode-stack .cw.key {{ color: {accent_soft}; }}

    /* Mode 6: Clean Dark Badge Block */
    .mode-badge .cap-box {{
      font-size: {48 if is_vert else 42}px; font-weight: 800; text-transform: uppercase;
      letter-spacing: 0.015em; background: rgba(12,16,26,0.88); padding: 12px 24px;
      border-radius: 12px; border-left: 6px solid {accent_soft};
      box-shadow: 0 12px 30px rgba(0,0,0,0.45);
    }}
    .mode-badge .cw.key {{ color: #4ade80; }}
  </style>

  <div id="root" data-composition-id="captions" data-start="0" data-duration="{video_dur:.2f}" data-width="{stage_w}" data-height="{stage_h}">
{chr(10).join(clips_html)}
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join("    " + tw for tw in tweens)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


def _build_motion_elements_html(
    beats: list[dict[str, Any]],
    *,
    stage_w: int,
    stage_h: int,
    video_dur: float,
    brand_name: str,
    accent_hex: str,
    accent_soft: str,
    protect_top: bool,
    logo_rel: str,
) -> str:
    """Editable inline HTML/SVG/GSAP overlays: progress rail, logo bug, chapter markers & callout cards."""
    is_vert = stage_h > stage_w
    top_pad = int(stage_h * (0.15 if protect_top else 0.135))
    chips_html: list[str] = []
    tweens: list[str] = []

    if logo_rel and not protect_top:
        chips_html.append(
            f'    <div id="brand_bug" class="clip brand-bug" data-start="0" data-duration="{video_dur:.2f}" data-track-index="1">\n'
            f'      <img src="{html.escape(logo_rel)}" alt="{html.escape(brand_name)}" />\n'
            f'    </div>'
        )

    for i, b in enumerate(beats):
        st, en = b["start"], b["end"]
        d = min(3.4, max(1.2, round(en - st - 0.35, 2)))
        if i == 0:
            # Opening Hero Title Banner (editable SVG/HTML — customize per video!)
            chips_html.append(
                f'    <div id="hero_card" class="clip hero-slot" data-start="{st + 0.15:.2f}" data-duration="{d:.2f}" data-track-index="2">\n'
                f'      <div id="hero_inner" class="hero-card">\n'
                f'        <div class="hero-eyebrow"><span class="dot"></span>{html.escape(brand_name.upper())}</div>\n'
                f'        <div class="hero-title">{html.escape(b["title"])}</div>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#hero_inner", {{ y: -26, opacity: 0, scale: 0.94 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.38, ease: "power3.out" }}, {st + 0.15:.2f});')
            tweens.append(f'tl.to("#hero_inner", {{ y: -14, opacity: 0, duration: 0.28, ease: "power2.in" }}, {st + 0.15 + d - 0.30:.2f});')
        else:
            cid = f"beat_chip_{i}"
            iid = f"beat_chip_in_{i}"
            sub = b["callout"] or f"0{i + 1} / 0{len(beats)}"
            chips_html.append(
                f'    <div id="{cid}" class="clip chapter-slot" data-start="{st + 0.18:.2f}" data-duration="{d:.2f}" data-track-index="2">\n'
                f'      <div id="{iid}" class="chapter-pill">\n'
                f'        <span class="pill-bar"></span>\n'
                f'        <div class="pill-copy">\n'
                f'          <div class="pill-sub">{html.escape(sub)}</div>\n'
                f'          <div class="pill-main">{html.escape(b["title"])}</div>\n'
                f'        </div>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#{iid}", {{ x: -24, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.30, ease: "power3.out" }}, {st + 0.18:.2f});')
            tweens.append(f'tl.to("#{iid}", {{ x: -12, opacity: 0, duration: 0.24, ease: "power2.in" }}, {st + 0.18 + d - 0.26:.2f});')

    # Progress rail animation (scaleX — pure GPU transform!)
    tweens.insert(0, f'tl.fromTo("#prog_fill", {{ scaleX: 0, transformOrigin: "0% 50%" }}, {{ scaleX: 1, duration: {video_dur:.2f}, ease: "none" }}, 0);')

    return f"""<template>
  <style>
    #root {{ position: relative; width: {stage_w}px; height: {stage_h}px; overflow: hidden; pointer-events: none; }}
    .prog-track {{
      position: absolute; left: 0; top: 0; width: 100%; height: 6px;
      background: rgba(255,255,255,0.14); z-index: 9;
    }}
    .prog-fill {{ width: 100%; height: 100%; background: linear-gradient(90deg, {accent_hex}, {accent_soft}); }}
    .brand-bug {{ position: absolute; right: 5%; top: {int(stage_h * 0.04)}px; opacity: 0.9; }}
    .brand-bug img {{ max-height: {58 if is_vert else 52}px; max-width: 150px; object-fit: contain; }}

    .hero-slot {{ position: absolute; left: 6%; right: 6%; top: {top_pad}px; display: flex; justify-content: center; }}
    .hero-card {{
      background: rgba(10,14,22,0.84); border: 1.5px solid rgba(255,255,255,0.20);
      border-radius: 20px; padding: 18px 34px; text-align: center;
      box-shadow: 0 18px 46px rgba(0,0,0,0.45);
    }}
    .hero-eyebrow {{
      display: inline-flex; align-items: center; gap: 10px;
      font-size: {28 if is_vert else 22}px; font-weight: 800; letter-spacing: 0.12em;
      color: {accent_soft}; margin-bottom: 6px;
    }}
    .hero-eyebrow .dot {{ width: 9px; height: 9px; border-radius: 50%; background: {accent_hex}; display: inline-block; }}
    .hero-title {{ font-size: {46 if is_vert else 40}px; font-weight: 900; color: #ffffff; letter-spacing: -0.025em; line-height: 1.08; }}

    .chapter-slot {{ position: absolute; left: 5.5%; top: {top_pad}px; }}
    .chapter-pill {{
      display: flex; align-items: stretch; gap: 14px;
      background: rgba(10,14,22,0.84); border: 1.5px solid rgba(255,255,255,0.16);
      border-radius: 14px; padding: 14px 24px 14px 14px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.40);
    }}
    .pill-bar {{ width: 6px; border-radius: 99px; background: {accent_soft}; flex-shrink: 0; }}
    .pill-sub {{ font-size: {28 if is_vert else 20}px; font-weight: 800; letter-spacing: 0.08em; color: {accent_soft}; text-transform: uppercase; }}
    .pill-main {{ font-size: {34 if is_vert else 28}px; font-weight: 800; color: #ffffff; letter-spacing: -0.015em; margin-top: 2px; }}
  </style>

  <div id="root" data-composition-id="motion-elements" data-start="0" data-duration="{video_dur:.2f}" data-width="{stage_w}" data-height="{stage_h}">
    <div id="prog_clip" class="clip prog-track" data-start="0" data-duration="{video_dur:.2f}" data-track-index="0">
      <div id="prog_fill" class="prog-fill"></div>
    </div>
{chr(10).join(chips_html)}
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join("    " + tw for tw in tweens)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["motion-elements"] = tl;
  </script>
</template>
"""


def _build_transitions_html(
    beats: list[dict[str, Any]],
    *,
    stage_w: int,
    stage_h: int,
    total_dur: float,
    accent_hex: str,
) -> str:
    """Custom CSS/SVG/GSAP optical transitions layered smoothly over every beat seam!"""
    fx_nodes: list[str] = []
    tweens: list[str] = []
    fx_cycle = ["sweep", "flash", "shutter", "vignette_dip", "leak"]
    for i in range(1, len(beats)):
        t_cut = beats[i]["start"]
        if t_cut <= 0.35 or t_cut >= total_dur - 0.35:
            continue
        plan_tx = beats[i].get("transition_in") if isinstance(beats[i].get("transition_in"), dict) else {}
        kind = str(plan_tx.get("optical_kind") or fx_cycle[(i - 1) % len(fx_cycle)])
        if kind == "none":
            continue
        cid = f"tx_{i}"
        iid = f"tx_in_{i}"
        st = round(max(0.0, t_cut - 0.18), 3)
        dur = max(0.24, min(0.85, float(plan_tx.get("duration_sec") or 0.42)))
        if kind == "sweep":
            fx_nodes.append(f'    <div id="{cid}" class="clip tx-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="1" data-layout-allow-overflow><div id="{iid}" class="tx-sweep"></div></div>')
            tweens.append(f'tl.fromTo("#{iid}", {{ x: "-120%", opacity: 0.9 }}, {{ x: "120%", opacity: 0.0, duration: {dur:.2f}, ease: "power2.inOut" }}, {st:.3f});')
        elif kind == "flash":
            fx_nodes.append(f'    <div id="{cid}" class="clip tx-slot" data-start="{st:.3f}" data-duration="0.34" data-track-index="1"><div id="{iid}" class="tx-flash"></div></div>')
            tweens.append(f'tl.fromTo("#{iid}", {{ opacity: 0 }}, {{ opacity: 0.42, duration: 0.10, ease: "power2.out" }}, {st + 0.04:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, duration: 0.22, ease: "power2.in" }}, {st + 0.14:.3f});')
        elif kind == "shutter":
            fx_nodes.append(f'    <div id="{cid}" class="clip tx-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="1"><div id="{iid}" class="tx-shutter"></div></div>')
            tweens.append(f'tl.fromTo("#{iid}", {{ scaleX: 0, transformOrigin: "0% 50%", opacity: 0.88 }}, {{ scaleX: 1, duration: 0.18, ease: "power3.in" }}, {st:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ scaleX: 0, transformOrigin: "100% 50%", duration: 0.22, ease: "power3.out" }}, {st + 0.18:.3f});')
        elif kind == "vignette_dip":
            fx_nodes.append(f'    <div id="{cid}" class="clip tx-slot" data-start="{st:.3f}" data-duration="0.46" data-track-index="1"><div id="{iid}" class="tx-dip"></div></div>')
            tweens.append(f'tl.fromTo("#{iid}", {{ opacity: 0 }}, {{ opacity: 0.65, duration: 0.18, ease: "sine.in" }}, {st:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, duration: 0.26, ease: "sine.out" }}, {st + 0.18:.3f});')
        else:
            fx_nodes.append(f'    <div id="{cid}" class="clip tx-slot" data-start="{st:.3f}" data-duration="0.50" data-track-index="1"><div id="{iid}" class="tx-leak"></div></div>')
            tweens.append(f'tl.fromTo("#{iid}", {{ opacity: 0, x: -40 }}, {{ opacity: 0.58, x: 20, duration: 0.22, ease: "sine.out" }}, {st:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, x: 80, duration: 0.26, ease: "sine.in" }}, {st + 0.22:.3f});')

    return f"""<template>
  <style>
    #root {{ position: relative; width: {stage_w}px; height: {stage_h}px; overflow: hidden; pointer-events: none; }}
    .vignette-base {{
      position: absolute; inset: 0;
      background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 58%, rgba(5,8,14,0.34) 100%);
    }}
    .tx-slot {{ position: absolute; inset: 0; overflow: hidden; }}
    .tx-sweep {{
      position: absolute; inset: 0;
      background: linear-gradient(108deg, rgba(255,255,255,0) 20%, rgba(255,255,255,0.68) 48%, {accent_hex} 52%, rgba(255,255,255,0) 80%);
      opacity: 0;
    }}
    .tx-flash {{ position: absolute; inset: 0; background: #fffdf5; opacity: 0; }}
    .tx-shutter {{ position: absolute; inset: 0; background: linear-gradient(90deg, #0b0e14, {accent_hex}); opacity: 0; }}
    .tx-dip {{ position: absolute; inset: 0; background: #070a10; opacity: 0; }}
    .tx-leak {{
      position: absolute; inset: -10%;
      background: radial-gradient(circle at 22% 38%, rgba(255,190,92,0.85), rgba(225,56,56,0.32) 38%, rgba(0,0,0,0) 70%);
      opacity: 0;
    }}
  </style>

  <div id="root" data-composition-id="transitions" data-start="0" data-duration="{total_dur:.2f}" data-width="{stage_w}" data-height="{stage_h}">
    <div id="vig_base" class="clip vignette-base" data-start="0" data-duration="{total_dur:.2f}" data-track-index="0"></div>
{chr(10).join(fx_nodes)}
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join("    " + tw for tw in tweens)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["transitions"] = tl;
  </script>
</template>
"""


def _build_endcard_html(
    *,
    stage_w: int,
    stage_h: int,
    endcard_dur: float,
    brand_name: str,
    cta_text: str,
    accent_hex: str,
    accent_soft: str,
    logo_rel: str,
) -> str:
    is_vert = stage_h > stage_w
    logo_tag = (
        f'<img id="ec_logo" class="ec-logo" src="{html.escape(logo_rel)}" alt="{html.escape(brand_name)}" />'
        if logo_rel else f'<div id="ec_logo" class="ec-mark">{html.escape(brand_name)}</div>'
    )
    return f"""<template>
  <style>
    #root {{
      position: relative; width: {stage_w}px; height: {stage_h}px; overflow: hidden;
      background: radial-gradient(ellipse at 50% 42%, #182033 0%, #0b0e16 70%);
      display: flex; align-items: center; justify-content: center;
    }}
    .ec-card {{
      display: flex; flex-direction: column; align-items: center; text-align: center;
      gap: 28px; padding: 64px 52px; max-width: 84%;
      border-radius: 32px; background: rgba(255,255,255,0.04);
      border: 1.5px solid rgba(255,255,255,0.14);
      box-shadow: 0 30px 90px rgba(0,0,0,0.55);
    }}
    .ec-logo {{ max-height: {120 if is_vert else 100}px; max-width: 420px; object-fit: contain; }}
    .ec-mark {{ font-size: {64 if is_vert else 56}px; font-weight: 900; color: #ffffff; letter-spacing: -0.03em; }}
    .ec-rule {{ width: 96px; height: 5px; border-radius: 99px; background: linear-gradient(90deg, {accent_hex}, {accent_soft}); }}
    .ec-cta {{
      font-size: {38 if is_vert else 32}px; font-weight: 800; color: #0b0e16;
      background: linear-gradient(135deg, #facc15, {accent_soft});
      padding: 20px 44px; border-radius: 999px; letter-spacing: -0.01em;
      box-shadow: 0 14px 40px rgba(0,0,0,0.40);
    }}
    .ec-sub {{ font-size: {30 if is_vert else 26}px; font-weight: 700; color: rgba(241,245,249,0.84); letter-spacing: 0.06em; text-transform: uppercase; }}
  </style>

  <div id="root" data-composition-id="endcard" data-start="0" data-duration="{endcard_dur:.2f}" data-width="{stage_w}" data-height="{stage_h}">
    <div id="ec_inner" class="ec-card">
      {logo_tag}
      <div id="ec_rule" class="ec-rule"></div>
      <div id="ec_sub" class="ec-sub">{html.escape(brand_name)}</div>
      <div id="ec_cta" class="ec-cta">{html.escape(cta_text)}</div>
    </div>
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#ec_inner", {{ scale: 0.92, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.45, ease: "power3.out" }}, 0.0);
    tl.fromTo("#ec_rule", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.40, ease: "power3.out" }}, 0.22);
    tl.fromTo("#ec_cta", {{ y: 20, opacity: 0, scale: 0.94 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.36, ease: "back.out(1.7)" }}, 0.42);
    tl.to("#ec_cta", {{ scale: 1.04, duration: 0.55, ease: "sine.inOut" }}, 1.15);
    tl.to("#ec_cta", {{ scale: 1.00, duration: 0.55, ease: "sine.inOut" }}, 1.70);
    window.__timelines = window.__timelines || {{}};
    window.__timelines["endcard"] = tl;
  </script>
</template>
"""


# ---------------------------------------------------------------------------
# Subcommand 1: create (Scaffold Bespoke HyperFrames Studio Project)
# ---------------------------------------------------------------------------
def create_blueprint(
    video_path: Path,
    *,
    prompt: str = "",
    client: str = "",
    episode: str = "",
    title: str = "",
    cta: str = "",
    endcard_sec: float = 3.2,
    clarity: float = 0.14,
    plan_path: Path | None = None,
    no_plan: bool = False,
) -> dict[str, Any]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    inf_client, inf_ep = _infer_client_episode(video_path)
    client_slug = client or inf_client
    ep_name = episode or inf_ep
    proj = resolve_project(ep_name, client=client_slug, must_exist=False).ensure()

    # Load explicit or auto-discovered pre_edit_plan.json (Plan-First workflow!)
    active_plan: dict[str, Any] = {}
    active_plan_file = ""
    if not no_plan:
        cand_plan = Path(plan_path) if plan_path else (proj.analysis_dir / "pre_edit_plan.json")
        if cand_plan.exists():
            try:
                loaded = json.loads(cand_plan.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict) and loaded.get("storyboard"):
                    active_plan = loaded
                    active_plan_file = str(cand_plan.resolve())
                    print(f"LOADED_PLAN: {cand_plan.name} (status={active_plan.get('status', 'draft')}, v{active_plan.get('plan_version', 1)})", flush=True)
            except Exception:
                active_plan = {}
    p_set = active_plan.get("settings") or {}
    p_cap = p_set.get("captions") or {}
    p_cam = p_set.get("camera_and_focus") or {}
    p_anim = p_set.get("animations") or {}
    p_col = p_set.get("color_and_clarity") or {}
    p_aud = p_set.get("audio") or {}
    p_exp = p_set.get("pacing_and_export") or {}
    if not prompt and active_plan.get("prompt"):
        prompt = str(active_plan["prompt"])
    if not title and active_plan.get("title"):
        title = str(active_plan["title"])
    if not cta and p_exp.get("endcard_cta"):
        cta = str(p_exp["endcard_cta"])
    if "endcard_sec" in p_exp and endcard_sec == 3.2:
        endcard_sec = float(p_exp["endcard_sec"])
    if "clarity" in p_col and clarity == 0.14:
        clarity = float(p_col["clarity"])

    # Load brand profile & style tokens (never locks motion creativity!)
    brand_name = client_slug.replace("_", " ").title()
    accent_hex = "#f5c96a"
    cta_text = cta or f"Follow {brand_name}"
    lut_path: Path | None = None
    biz_summary = ""
    bp_file = proj.client_dir / "brand.json"
    if bp_file.exists():
        try:
            bd = json.loads(bp_file.read_text(encoding="utf-8"))
            brand_name = str(bd.get("business_name") or brand_name)
            accent_hex = str(bd.get("brand_color") or bd.get("accent_color") or accent_hex)
            if not cta and bd.get("default_cta"):
                cta_text = str(bd["default_cta"]).split("/")[0].strip()
            lut_rel = str(bd.get("default_lut") or "")
            if lut_rel and (ROOT / lut_rel).exists():
                lut_path = ROOT / lut_rel
            biz_summary = brand_kit.format_business_summary(bd)
        except Exception:
            pass
    accent_soft = _readable_hex(accent_hex)

    learned = style_learner.load_learned_style(client_slug)
    l_prefs = learned.get("preferences") or {}
    target_lufs = float(p_aud.get("target_lufs") or l_prefs.get("target_lufs") or -14.5)
    if p_col.get("lut") and (LUTS_DIR / str(p_col["lut"])).exists():
        lut_path = LUTS_DIR / str(p_col["lut"])
    elif not lut_path and l_prefs.get("lut") and (LUTS_DIR / str(l_prefs["lut"])).exists():
        lut_path = LUTS_DIR / str(l_prefs["lut"])

    # Allocate versioned project folder (never overwrites!)
    cuts_dir = proj.merged_dir / proj.project
    prev_dir = proj.previews_dir / proj.project
    base_stem, version_num, _, _ = versioning.allocate_edit_pair(video_path, cuts_dir, prev_dir, proj.deliveries_dir)
    studio_dir = proj.scenes_dir / f"{base_stem}_v{version_num}_studio"
    while studio_dir.exists():
        version_num += 1
        studio_dir = proj.scenes_dir / f"{base_stem}_v{version_num}_studio"

    (studio_dir / "compositions").mkdir(parents=True, exist_ok=True)
    (studio_dir / "assets" / "video").mkdir(parents=True, exist_ok=True)
    (studio_dir / "assets" / "audio").mkdir(parents=True, exist_ok=True)
    (studio_dir / "assets" / "img").mkdir(parents=True, exist_ok=True)

    info = scene_builder._probe_video(video_path)
    src_w, src_h, fps, video_dur, has_audio = info["width"], info["height"], info["fps"], info["duration"], info["has_audio"]
    stage_w, stage_h, aspect = _logical_stage(src_w, src_h)
    protect_top = _detect_top_edge_badge(video_path, min(1.5, video_dur * 0.2))
    face_box = spatial_captions.detect_face_box_norm(video_path, min(1.5, video_dur * 0.25))

    print(f"=== Bespoke Expert Blueprint v{version_num}: {base_stem} ({aspect} · {src_w}x{src_h}@{fps:.2f}fps · top_badge={protect_top}) ===", flush=True)

    # 1. Lightly grade base footage (preserve native resolution & FPS, grain=0, skin-safe LUT blend!)
    graded_mp4 = studio_dir / "assets" / "video" / "base_graded.mp4"
    lut_strength = max(0.0, min(1.0, float(p_col.get("lut_strength") if p_col.get("lut_strength") is not None else 0.52)))
    eff_clarity = float(clarity)
    if face_box and bool(p_col.get("skin_safe_sharpening", True)) and eff_clarity > 0.14:
        eff_clarity = 0.14
    exp_expr = scene_builder._auto_exposure_expr(video_path)
    print(f"[1/4] Grading base footage (native res/FPS, grain=0, lut_strength={lut_strength:.2f}, clarity={eff_clarity:.2f})...", flush=True)
    if lut_path and lut_path.exists() and lut_strength < 0.99:
        pre = f"{exp_expr}," if exp_expr else ""
        post = f",cas=strength={max(0.0, min(0.35, eff_clarity)):.2f}" if eff_clarity > 0.01 else ""
        fc_grade = (
            f"[0:v]{pre}split=2[dry][wet_in];"
            f"[wet_in]lut3d=file='{_esc_filter_path(lut_path)}':interp=tetrahedral[wet];"
            f"[dry][wet]blend=all_expr='A*(1-{lut_strength:.2f})+B*{lut_strength:.2f}'{post},format=yuv420p[vout]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path),
            "-filter_complex", fc_grade, "-map", "[vout]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", str(graded_mp4),
        ], check=True, creationflags=_NO_WIN)
    else:
        vf_grade: list[str] = []
        if exp_expr:
            vf_grade.append(exp_expr)
        if lut_path and lut_path.exists():
            vf_grade.append(f"lut3d=file='{_esc_filter_path(lut_path)}':interp=tetrahedral")
        if eff_clarity > 0.01:
            vf_grade.append(f"cas=strength={max(0.0, min(0.35, eff_clarity)):.2f}")
        vf_grade.append("format=yuv420p")
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path),
            "-vf", ",".join(vf_grade), "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", str(graded_mp4),
        ], check=True, creationflags=_NO_WIN)

    # 2. Transcribe script (or reuse cached transcript.json!) + fuzzy brand spelling fix!
    print("[2/4] Loading word-level Whisper transcript...", flush=True)
    wh_prompt = " ".join(x for x in [brand_name, biz_summary[:140]] if x).strip()
    segs, tr_json = scene_builder._load_or_transcribe_script(video_path, proj.analysis_dir, studio_dir, initial_prompt=wh_prompt)
    if segs and brand_name:
        glossary = {}
        if bp_file.exists():
            try:
                _bd2 = json.loads(bp_file.read_text(encoding="utf-8"))
                glossary = dict(_bd2.get("spelling_fixes") or _bd2.get("glossary") or {})
            except Exception:
                pass
        segs = scene_builder.fix_transcript_brand_spelling(segs, brand_name, glossary)
    if active_plan.get("storyboard"):
        beats = [
            {
                "index": int(b.get("index") or (idx + 1)),
                "start": float(b["start"]),
                "end": float(b["end"]),
                "title": str(b.get("title") or f"Beat {idx + 1}"),
                "text": str(b.get("spoken_text") or ""),
                "callout": str(b.get("callout") or ""),
                "captions": b.get("captions"),
                "camera": b.get("camera"),
                "transition_in": b.get("transition_in"),
                "animation": b.get("animation"),
                "broll": b.get("broll"),
                "real_numbers": b.get("real_numbers"),
                "role": b.get("role"),
            }
            for idx, b in enumerate(active_plan["storyboard"])
        ]
    else:
        beats = _split_script_beats(segs, video_dur)
    cap_max_words = max(1, min(10, int(p_cap.get("max_words") or 3)))
    cap_groups = _chunk_caption_beats(segs, max_words=cap_max_words)
    if p_cam.get("protect_top_badge"):
        protect_top = True
    if p_cap.get("accent_hex"):
        accent_soft = _readable_hex(str(p_cap["accent_hex"]), fallback=accent_soft)

    # 3. RNNoise wet/dry voice repair + voice polish + BPM-matched ducked music + restrained SFX cues
    has_endcard = endcard_sec >= 1.0
    total_dur = round(video_dur + (endcard_sec if has_endcard else 0.0), 2)
    audio_master = studio_dir / "assets" / "audio" / "audio_master.wav"
    music_used = ""
    if has_audio:
        rn_wet = float(p_aud.get("rnnoise_wet_dry") if p_aud.get("rnnoise_wet_dry") is not None else 0.68)
        print(f"[3/4] Mastering audio (RNNoise wet/dry={rn_wet:.2f} + polish + ducked music + restrained SFX)...", flush=True)
        voice_wav = studio_dir / "assets" / "audio" / "_voice_repaired.wav"
        voice_wet = studio_dir / "assets" / "audio" / "_voice_wet.wav"
        rep_ok, _ = toolchain_runner.repair_voice_with_rnnoise(video_path, voice_wet)
        if rep_ok and voice_wet.exists() and rn_wet < 0.99:
            try:
                import voice_polish
                fc_aud = voice_polish.build_rnnoise_wet_dry_command_filter(rn_wet)
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(video_path), "-i", str(voice_wet),
                    "-filter_complex", fc_aud, "-map", "[aout]",
                    "-ar", "48000", "-ac", "2", str(voice_wav),
                ], check=True, creationflags=_NO_WIN)
            except Exception:
                shutil.copy2(str(voice_wet), str(voice_wav))
            voice_wet.unlink(missing_ok=True)
        elif rep_ok and voice_wet.exists():
            shutil.move(str(voice_wet), str(voice_wav))
        else:
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(video_path), "-vn", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(voice_wav),
            ], check=False, creationflags=_NO_WIN)
        try:
            import voice_polish
            af_final = voice_polish.build_voice_polish_filter(rnnoise_wet_dry=rn_wet, target_lufs=target_lufs)
        except Exception:
            af_final = f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11"
        music_path = scene_builder._pick_music_track("auto", prompt, proj.client_dir)
        cues: list[dict[str, Any]] = []
        hook_sfx = scene_builder._pick_sfx("none", is_hook=True)
        if hook_sfx:
            cues.append({"at": 0.08, "file": str(hook_sfx), "volume": 0.20, "max_duration": 1.2})
        for i, b in enumerate(beats[1:], 1):
            b_tx = b.get("transition_in") if isinstance(b.get("transition_in"), dict) else {}
            if b_tx and str(b_tx.get("optical_kind") or "none") == "none":
                continue  # Respect De-AI straight-cut restraint budget!
            tx_name = str(b_tx.get("xfade") or ("whip_left", "zoom_in", "film_burn", "luma_fade")[(i - 1) % 4])
            sp = scene_builder._pick_sfx(tx_name, is_hook=False)
            if sp:
                gain_j = float(((b_tx.get("sfx_variation") or {}).get("gain_jitter_db")) or 0.0)
                vol = max(0.08, min(0.32, 0.20 * (10 ** (gain_j / 20.0))))
                cues.append({"at": max(0.0, b["start"] - 0.12), "file": str(sp), "volume": round(vol, 3), "max_duration": 1.0})
        if music_path and music_path.exists():
            music_used = music_path.name
            try:
                from sfx_mixer import build_mix
                raw_mix = studio_dir / "assets" / "audio" / "_mix_raw.wav"
                build_mix(
                    str(voice_wav), str(music_path), cues, total_dur, str(raw_mix),
                    music_vol=0.17, music_tail_start=max(1.0, video_dur - 3.5),
                )
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(raw_mix), "-af", af_final,
                    "-ar", "48000", "-ac", "2", str(audio_master),
                ], check=True, creationflags=_NO_WIN)
                raw_mix.unlink(missing_ok=True)
            except Exception:
                shutil.copy2(str(voice_wav), str(audio_master))
        else:
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(voice_wav), "-af", af_final,
                "-ar", "48000", "-ac", "2", str(audio_master),
            ], check=False, creationflags=_NO_WIN)
        voice_wav.unlink(missing_ok=True)

    # Copy brand logo locally into project assets/img/ (relative path only!)
    logo_rel = ""
    logo_src = scene_builder._find_client_logo(proj.client_dir)
    if logo_src and logo_src.exists():
        dst_logo = studio_dir / "assets" / "img" / f"logo{logo_src.suffix.lower()}"
        shutil.copy2(str(logo_src), str(dst_logo))
        logo_rel = f"assets/img/{dst_logo.name}"

    # 4. Write fully editable HyperFrames + GSAP compositions + DIRECTOR_BRIEF.md
    print("[4/4] Writing editable HyperFrames + GSAP compositions...", flush=True)
    video_title = title or beats[0]["title"] or f"{brand_name} — {ep_name}"
    (studio_dir / "index.html").write_text(
        _build_index_html(
            title=video_title, brand_name=brand_name, accent_hex=accent_hex, accent_soft_hex=accent_soft,
            stage_w=stage_w, stage_h=stage_h, video_dur=video_dur, endcard_dur=endcard_sec,
            beats=beats, face_box=face_box, protect_top=protect_top,
            has_audio=(has_audio and audio_master.exists()), has_endcard=has_endcard,
            focus_anchor=p_cam.get("focus_anchor") if isinstance(p_cam.get("focus_anchor"), dict) else None,
        ),
        encoding="utf-8",
    )
    (studio_dir / "compositions" / "captions.html").write_text(
        _build_captions_html(
            cap_groups, beats, stage_w=stage_w, stage_h=stage_h,
            video_dur=video_dur, accent_soft=accent_soft, face_box=face_box,
            prompt=f"{prompt} {biz_summary}",
            mode_override=str(p_cap.get("bespoke_mode") or ""),
            want_multi_override=(not bool(p_cap.get("cohesive_family", True))) if p_cap else None,
            ease_override=str(p_anim.get("ease") or ""),
        ),
        encoding="utf-8",
    )
    me_html = _build_motion_elements_html(
        beats, stage_w=stage_w, stage_h=stage_h, video_dur=video_dur,
        brand_name=brand_name, accent_hex=accent_hex, accent_soft=accent_soft,
        protect_top=protect_top, logo_rel=logo_rel,
    )
    if active_plan:
        try:
            import motion_blocks
            mb_html, mb_js = motion_blocks.build_motion_blocks_from_plan(
                active_plan, stage_w=stage_w, stage_h=stage_h, accent_hex=accent_soft,
                top_pad_px=int(stage_h * (0.23 if protect_top else 0.21)),
            )
            if mb_html:
                me_html = me_html.replace("  </style>", f"    {motion_blocks.build_css()}  </style>", 1)
                me_html = me_html.replace("  </div>\n\n  <script>", f"{mb_html}\n  </div>\n\n  <script>", 1)
                me_html = me_html.replace("    window.__timelines =", f"{mb_js}\n    window.__timelines =", 1)
        except Exception:
            pass
    (studio_dir / "compositions" / "motion_elements.html").write_text(me_html, encoding="utf-8")
    (studio_dir / "compositions" / "transitions.html").write_text(
        _build_transitions_html(
            beats, stage_w=stage_w, stage_h=stage_h, total_dur=total_dur, accent_hex=accent_hex,
        ),
        encoding="utf-8",
    )
    if has_endcard:
        (studio_dir / "compositions" / "endcard.html").write_text(
            _build_endcard_html(
                stage_w=stage_w, stage_h=stage_h, endcard_dur=endcard_sec,
                brand_name=brand_name, cta_text=cta_text, accent_hex=accent_hex,
                accent_soft=accent_soft, logo_rel=logo_rel,
            ),
            encoding="utf-8",
        )

    # Write DIRECTOR_BRIEF.md so the AI agent knows how to go ABOVE the starter scaffold!
    beat_rows = "\n".join(
        f"| B{b['index']} | `{b['start']:.2f}s–{b['end']:.2f}s` | {b['title']} | {b['text'][:110].replace('|', '/')} |"
        for b in beats
    )
    brief = f"""# Bespoke Director Brief — {video_title} (`v{version_num}`)

> **Expert Mode (Zero Template Ceiling!):**
> The starter HTML/SVG/GSAP files in this folder are a **launch pad**, NOT the limit.
> Redesign, invent, and hand-craft **custom** SVG diagrams, animated charts, kinetic typography,
> bespoke transitions, glass cards, comparison matrices, Blender 3D cutaways, or curved `<textPath>`
> captions tailored strictly to the spoken script below!

## Project Specs
- **Client / Brand:** `{brand_name}` (`{client_slug}`) | **Episode:** `{ep_name}`
- **Source Video:** `{video_path.resolve()}` (`{src_w}x{src_h}` @ `{fps:.2f}` fps, `{video_dur:.2f}s`, aspect `{aspect}`)
- **Stage:** `{stage_w}x{stage_h}` (render `--resolution 4k` for true 4K master!)
- **Brand Colors:** accent `{accent_hex}`, readable-accent `{accent_soft}`
- **Face Anchor (YuNet):** `{json.dumps(face_box) if face_box else 'not detected (centered 50%, 36%)'}`
- **Top-Edge Burned Badge Detected:** `{protect_top}` {"*(zoom anchored at y=0% so top badge NEVER crops!)*" if protect_top else ""}
- **Audio Master:** `assets/audio/audio_master.wav` (RNNoise + `{music_used or 'no music'}` + SFX @ `{target_lufs:.1f} LUFS`)
- **Creative Prompt:** {prompt or '(none supplied)'}
{f"- **Pre-Edit Plan:** `{active_plan_file}` (`status={active_plan.get('status', 'draft')}`)" if active_plan_file else ""}
{f"- **Visual Storyboard:** `{(active_plan.get('artifacts') or {}).get('storyboard_md', '')}`" if active_plan and (active_plan.get('artifacts') or {}).get('storyboard_md') else ""}
{f"- **Brand Profile:** {biz_summary}" if biz_summary else ""}

## Spoken Beat Sheet (Design Custom Visuals Per Beat!)
| Beat | Time | Suggested Title | Spoken Words |
|---|---|---|---|
{beat_rows}

## Unlimited Custom Craft Ideas (Mix & Invent Freely!)
- **Bespoke Visuals (`compositions/motion_elements.html`):** Animated inline SVG explainer diagrams matching what is spoken, side-by-side comparison cards, odometer counters, leader-line spec callouts, Blender 5.3 3D exploded loops (`assets/video/*.mp4`), or clean verified photos (`assets/img/*`).
- **Kinetic Captions (`compositions/captions.html`):** Per-word spring pops, clip-path mask wipes, SVG curved `<textPath>`, hollow stroke-to-fill reveals, marker highlight swipes, 3D perspective flips, italic serif editorial emphasis, dual-line counter-slides.
- **Camera Rig (`index.html` `mainTl`):** Exponential snap-hook zoom, ease-out dolly pushes, parallax counter-drifts, breathing handheld drift, wide breather resets, subtle Dutch micro-tilt.
- **Transitions (`compositions/transitions.html`):** Light-leak sweeps, radial iris rings, geometric SVG curtain wipes, directional motion whips, film-burn flashes, split-shutter slides, luma dips.

## Verify & Render Commands
```powershell
# 1. Lint + WCAG contrast + face-overlap + craft verification:
hyperframes check "{studio_dir}" --json

# 2. Render versioned preview/final MP4 + QA contact sheet + Cine Score:
python ovs.py studio-render --project "{studio_dir}" --mode preview {"--res 4k" if max(src_w, src_h) >= 2160 else "--res 1080p"}
```
*(Always inspect the generated `*_QA_SHEET.jpg` with `read_file` before delivering!)*
"""
    (studio_dir / "DIRECTOR_BRIEF.md").write_text(brief, encoding="utf-8")

    meta = {
        "version": version_num,
        "client": client_slug,
        "episode": ep_name,
        "base_stem": base_stem,
        "studio_dir": str(studio_dir.resolve()),
        "source": str(video_path.resolve()),
        "stage": f"{stage_w}x{stage_h}",
        "source_res": f"{src_w}x{src_h}",
        "fps": fps,
        "duration": total_dur,
        "protect_top": protect_top,
        "beats": len(beats),
        "caption_groups": len(cap_groups),
        "brief_md": str((studio_dir / "DIRECTOR_BRIEF.md").resolve()),
        "plan_json": active_plan_file,
        "storyboard_md": str((active_plan.get("artifacts") or {}).get("storyboard_md") or "") if active_plan else "",
        "transcript_json": str(tr_json) if tr_json else "",
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    (studio_dir / "blueprint.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


# ---------------------------------------------------------------------------
# Subcommand 2: render (Check -> HyperFrames Render -> Version -> QA Sheet)
# ---------------------------------------------------------------------------
def render_studio_project(
    studio_dir: Path,
    *,
    mode: str = "preview",
    res: str = "auto",
    fps: str = "auto",
    watermark: str = "DRAFT - APPROVAL COPY",
    skip_check: bool = False,
) -> dict[str, Any]:
    if not studio_dir.exists() or not (studio_dir / "index.html").exists():
        raise FileNotFoundError(f"HyperFrames project not found: {studio_dir}")
    meta_file = studio_dir / "blueprint.meta.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}

    hf = shutil.which("hyperframes")
    if not hf:
        raise RuntimeError("hyperframes CLI not found on PATH. Install via: npm install -g hyperframes")

    client_slug = str(meta.get("client") or "default_client")
    ep_name = str(meta.get("episode") or studio_dir.parent.name)
    src_path = Path(str(meta.get("source") or studio_dir))
    proj = resolve_project(ep_name, client=client_slug, must_exist=False).ensure()

    # Determine resolution cleanly (preserve 4K when source is >= 2160px!)
    src_res = str(meta.get("source_res") or "1080x1920")
    try:
        sw, sh = [int(x) for x in src_res.lower().split("x")]
    except Exception:
        sw, sh = 1080, 1920
    want_4k = (res == "4k") or (res == "auto" and max(sw, sh) >= 2160)
    out_fps = str(int(round(float(meta.get("fps") or 30)))) if fps == "auto" else str(fps)

    # Optional pre-flight check
    check_summary = {}
    if not skip_check:
        print(f"[1/4] Running hyperframes check on {studio_dir.name}...", flush=True)
        chk = subprocess.run([hf, "check", str(studio_dir), "--json"], capture_output=True, text=True, timeout=180, creationflags=_NO_WIN)
        try:
            check_summary = json.loads(chk.stdout or "{}")
        except Exception:
            check_summary = {"exit_code": chk.returncode}

    cuts_dir = proj.merged_dir / proj.project
    prev_dir = proj.previews_dir / proj.project
    base_stem, version_num, cut_out, prev_out = versioning.allocate_edit_pair(
        src_path, cuts_dir, prev_dir, proj.deliveries_dir
    )
    render_cmd = [hf, "render", str(studio_dir), "--output", str(cut_out), "--fps", out_fps]
    if want_4k:
        res_preset = "portrait-4k" if sh > sw else ("square-4k" if abs(sh - sw) < 120 else "landscape-4k")
        render_cmd += ["--resolution", res_preset]
    print(f"[2/4] Rendering HyperFrames {res_preset if want_4k else '1080p'} @ {out_fps}fps -> {cut_out.name}...", flush=True)
    r = subprocess.run(render_cmd, check=False, creationflags=_NO_WIN)
    if r.returncode != 0 or not cut_out.exists():
        raise RuntimeError(f"hyperframes render failed with exit {r.returncode}")

    primary_out = cut_out
    if mode == "final":
        _, _, final_out = versioning.allocate_final_path(cut_out, proj.deliveries_dir, preferred_version=version_num)
        shutil.copy2(str(cut_out), str(final_out))
        primary_out = final_out
        print(f"[3/4] FINAL_EXPORT: {final_out}", flush=True)
    elif mode == "preview":
        review_draft = SRC / "agency" / "review_draft.py"
        if review_draft.exists():
            subprocess.run(
                [sys.executable, str(review_draft), "--input", str(cut_out), "--out", str(prev_out), "--text", watermark],
                check=False,
            )
            if prev_out.exists():
                primary_out = prev_out
                print(f"[3/4] PREVIEW_WM: {prev_out}", flush=True)

    qa_dir = proj.analysis_dir / "qa" / f"{base_stem}_v{version_num}_studio"
    qa_dir.mkdir(parents=True, exist_ok=True)
    qa_sheet = qa_dir / f"{base_stem}_v{version_num}_QA_SHEET.jpg"
    print("[4/4] Building QA Contact Sheet + Cine Score...", flush=True)
    vision_reviewer.build_video_contact_sheet(primary_out, qa_sheet, num_frames=6)
    score_res: dict[str, Any] = {}
    try:
        score_res = cinematography_qa.analyze_cinematography(primary_out, qa_dir)
    except Exception:
        pass

    result = {
        "version": version_num,
        "mode": mode,
        "resolution": "4k" if want_4k else "1080p",
        "fps": out_fps,
        "cut_out": str(cut_out.resolve()),
        "output": str(primary_out.resolve()),
        "qa_sheet": str(qa_sheet.resolve()) if qa_sheet.exists() else "",
        "score_100": score_res.get("score_100"),
        "score_overlay": score_res.get("overlay_png", ""),
        "check_summary": check_summary.get("summary") if isinstance(check_summary, dict) else {},
        "studio_dir": str(studio_dir.resolve()),
    }
    primary_out.with_suffix(".meta.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.1 — Bespoke Expert Director (HyperFrames + GSAP).")
    sub = ap.add_subparsers(dest="action", required=True)

    p_c = sub.add_parser("create", help="Scaffold an editable HyperFrames + GSAP studio project")
    p_c.add_argument("--video", required=True)
    p_c.add_argument("--prompt", default="")
    p_c.add_argument("--client", default="")
    p_c.add_argument("--episode", default="")
    p_c.add_argument("--title", default="")
    p_c.add_argument("--cta", default="")
    p_c.add_argument("--endcard-sec", type=float, default=3.2)
    p_c.add_argument("--clarity", type=float, default=0.14)
    p_c.add_argument("--plan", default="", help="Optional pre_edit_plan.json from `ovs.py plan`")
    p_c.add_argument("--no-plan", action="store_true", help="Ignore auto-discovered pre_edit_plan.json")
    p_c.add_argument("--json", action="store_true")

    p_r = sub.add_parser("render", help="Check, render, version, watermark & QA-score a HyperFrames studio project")
    p_r.add_argument("--project", required=True)
    p_r.add_argument("--mode", choices=["cut", "preview", "final"], default="preview")
    p_r.add_argument("--res", choices=["auto", "1080p", "4k"], default="auto")
    p_r.add_argument("--fps", default="auto")
    p_r.add_argument("--watermark", default="DRAFT - APPROVAL COPY")
    p_r.add_argument("--skip-check", action="store_true")
    p_r.add_argument("--json", action="store_true")

    args = ap.parse_args()
    if args.action == "create":
        res = create_blueprint(
            Path(args.video), prompt=args.prompt, client=args.client, episode=args.episode,
            title=args.title, cta=args.cta, endcard_sec=args.endcard_sec, clarity=args.clarity,
            plan_path=Path(args.plan) if args.plan else None,
            no_plan=args.no_plan,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"\nBLUEPRINT_READY v{res['version']} -> {res['studio_dir']}")
            print(f"BRIEF: {res['brief_md']}")
            print(f"NEXT: Customize compositions/*.html + index.html, then run:\n  python ovs.py studio-render --project \"{res['studio_dir']}\" --mode preview")
    else:
        res = render_studio_project(
            Path(args.project), mode=args.mode, res=args.res, fps=args.fps,
            watermark=args.watermark, skip_check=args.skip_check,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"\nSTUDIO_RENDER_DONE v{res['version']} -> {res['output']}")
            if res.get("qa_sheet"):
                print(f"QA SHEET (inspect with read_file): {res['qa_sheet']}")
            if res.get("score_100") is not None:
                print(f"CINE SCORE: {res['score_100']}/100")


if __name__ == "__main__":
    main()
