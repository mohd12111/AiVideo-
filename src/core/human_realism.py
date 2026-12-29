#!/usr/bin/env python3
"""
Open Video Studio v8.4 — De-AI / Human-Realism Suite & AI-Tell Auditor.

100% local, zero AI tokens, zero browser UI.
Removes the predictable fingerprints that make automated edits scream "AI-edited!":
  1. Restraint Budget & Asymmetry: ~80% clean straight cuts, capped optical
     transitions & graphic cards per minute, and natural rhythm variation.
  2. Human Voice & Pacing Imperfection: wet/dry RNNoise blend (0.68, never 100%),
     shortened natural breaths (180ms), consonant/reverb tails (95ms), and
     reaction holds (0.4–0.8s) after punchlines/CTAs.
  3. Meaning-Driven Caption Highlights: never highlights boring long adverbs
     ("automatically", "basically", "literally"); prioritizes real numbers,
     contrasts, outcomes & strong nouns/verbs; caps emphasis frequency.
  4. Organic Camera & Timing Variation: breaks rigid left/right/left loops,
     locks true stillness on trust/proof/CTA moments, varies easing curves,
     and adds subtle deterministic human timing jitter (±35–75ms).
  5. SFX Variation Pool: subtle pitch/gain/HPF drift so identical cues never
     sound copy-pasted back-to-back.
  6. Skin-Safe Grade & Footage-Native Palette: dynamic LUT blend (0.45–0.65),
     skin-safe CAS sharpening cap on close-ups, and frame-sampled accent color.
  7. B-Roll Continuity Check: flags FPS/resolution mismatches between A-roll
     and B-roll assets.
  8. Automated AI-Tell Auditor (`0–100` Human-Realism Score).

Usage:
  python ovs.py ai-tell-check --plan <pre_edit_plan.json>
  python ovs.py ai-tell-check --plan <pre_edit_plan.json> --apply --out-dir <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# Words that automated "highlight the longest word" engines wrongly emphasize
BORING_LONG_WORDS = {
    "automatically", "basically", "literally", "actually", "completely",
    "definitely", "obviously", "essentially", "especially", "immediately",
    "particularly", "specifically", "successfully", "traditionally",
    "approximately", "understand", "understanding", "everything", "something",
    "anything", "everyone", "somebody", "however", "therefore", "moreover",
    "furthermore", "otherwise", "because", "through", "between", "without",
    "another", "different", "important", "possible", "actually", "really",
    "simply", "easily", "usually", "normally", "probably", "certainly",
    "generally", "typically", "carefully", "seriously", "literally", "always",
    "already", "perhaps", "together", "against", "towards", "looking",
    "getting", "making", "saying", "trying", "having", "coming", "going",
    "single", "every", "these", "those", "their", "there", "where", "which",
    "would", "could", "should", "about", "after", "before", "being",
}

POWER_WORDS = {
    "stop", "never", "free", "save", "fast", "faster", "best", "worst",
    "mistake", "secret", "proof", "real", "true", "zero", "instant", "now",
    "only", "first", "last", "double", "triple", "cut", "cuts", "boost",
    "drop", "fail", "win", "clean", "sharp", "built", "proven", "trusted",
    "order", "book", "call", "visit", "try", "fix", "upgrade", "replace",
}

EASE_POOL = [
    "power2.out",
    "power3.out",
    "cubic-bezier(0.22, 1, 0.36, 1)",
    "sine.out",
    "expo.out",
    "power2.inOut",
]

DEFAULT_EDITORIAL_ACCENT = "#e8d2a6"


def _det_unit(seed: str) -> float:
    """Deterministic pseudo-random float in [-1.0, 1.0] for reproducible human feel."""
    h = hashlib.sha256(seed.encode("utf-8")).digest()
    val = int.from_bytes(h[:4], "big") / 0xFFFFFFFF
    return val * 2.0 - 1.0


def score_caption_word(raw_word: str) -> float:
    """Score how meaningful a word is to emphasize visually (higher = more meaningful)."""
    w_raw = (raw_word or "").strip()
    core = re.sub(r"^[^\w%$₹]+|[^\w%$₹]+$", "", w_raw).lower()
    if not core:
        return -10.0
    if any(ch.isdigit() for ch in core) or any(sym in core for sym in ("%", "$", "₹")):
        return 10.0
    if core in BORING_LONG_WORDS:
        return -4.0
    if core in POWER_WORDS:
        return 6.5
    if len(core) <= 2:
        return -2.0
    # Prefer crisp concrete nouns/verbs over bloated 12-char adverbs
    if core.endswith("ly") and len(core) >= 7:
        return -3.0
    if 4 <= len(core) <= 9:
        return 2.5
    return 1.0


def pick_meaning_keyword_index(words: list[str]) -> int:
    """Return index of the most meaningful word in a caption burst (or -1 if none deserve pop)."""
    if not words:
        return -1
    best_idx = -1
    best_score = 1.5  # threshold: skip boring phrases with zero meaningful emphasis
    for i, wd in enumerate(words):
        sc = score_caption_word(wd)
        if sc > best_score:
            best_score = sc
            best_idx = i
    return best_idx


def pick_meaning_keywords(text: str, limit: int = 2) -> list[str]:
    """Select up to `limit` genuinely meaningful words strictly from spoken text."""
    seen: set[str] = set()
    scored: list[tuple[float, str]] = []
    for raw in re.findall(r"[a-zA-Z0-9%$₹]+", text or ""):
        low = raw.lower()
        if low in seen:
            continue
        sc = score_caption_word(raw)
        if sc >= 2.0:
            seen.add(low)
            scored.append((sc, raw))
    scored.sort(key=lambda kv: (-kv[0], len(kv[1])))
    return [w for _, w in scored[:limit]]


def sample_footage_palette(video_path: Path | None) -> dict[str, Any]:
    """
    Sample a grounded, tasteful accent color directly from the actual video frame
    (avoids generic neon #facc15 yellow!). Falls back cleanly if cv2/PIL missing.
    """
    fallback = {
        "sampled": False,
        "accent_hex": DEFAULT_EDITORIAL_ACCENT,
        "source": "warm_editorial_fallback",
    }
    if video_path is None or not video_path.exists():
        return fallback
    try:
        import cv2
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return fallback
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * 0.35))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return fallback
        small = cv2.resize(frame, (120, 120), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)
        # Keep mid-bright, softly saturated tones; skip pure darks, blown whites & garish neons
        mask = (hsv[:, 1] >= 40) & (hsv[:, 1] <= 170) & (hsv[:, 2] >= 90) & (hsv[:, 2] <= 230)
        if mask.sum() < 80:
            return fallback
        med_hsv = np.median(hsv[mask], axis=0).astype(np.uint8)
        # Gently lift brightness for crisp subtitle contrast
        med_hsv[1] = min(135, max(48, int(med_hsv[1])))
        med_hsv[2] = max(210, int(med_hsv[2]))
        bgr = cv2.cvtColor(med_hsv.reshape(1, 1, 3), cv2.COLOR_HSV2BGR)[0, 0]
        hx = f"#{int(bgr[2]):02x}{int(bgr[1]):02x}{int(bgr[0]):02x}"
        return {"sampled": True, "accent_hex": hx, "source": "footage_frame_median"}
    except Exception:
        return fallback


def _probe_stream_fps_res(path: Path) -> tuple[float, int, int]:
    import shutil
    import subprocess
    if not path.exists() or not shutil.which("ffprobe"):
        return 0.0, 0, 0
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(path)],
            capture_output=True, text=True, check=True,
        )
        vs = (json.loads(r.stdout).get("streams") or [{}])[0]
        num, den = (str(vs.get("r_frame_rate") or "0/1") + "/1").split("/")[:2]
        return round(float(num) / max(1.0, float(den)), 2), int(vs.get("width") or 0), int(vs.get("height") or 0)
    except Exception:
        return 0.0, 0, 0


def check_broll_continuity(plan: dict[str, Any]) -> list[str]:
    """Flag FPS or resolution mismatches between A-roll and matched B-roll videos."""
    und = plan.get("understanding") or {}
    a_fps = float(und.get("fps") or 30.0)
    a_max = max(int(und.get("width") or 1080), int(und.get("height") or 1920))
    warnings: list[str] = []
    for b in plan.get("storyboard") or []:
        br = b.get("broll") or {}
        if not br.get("enabled") or not br.get("asset_path"):
            continue
        bp = Path(str(br["asset_path"]))
        if bp.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
            continue
        bfps, bw, bh = _probe_stream_fps_res(bp)
        if bfps > 0 and abs(bfps - a_fps) >= 5.0:
            warnings.append(f"{b.get('id')}: B-roll '{bp.name}' is {bfps} fps vs A-roll {a_fps} fps (convert cadence before cutting!).")
        if bw > 0 and a_max >= 1920 and max(bw, bh) < 1080:
            warnings.append(f"{b.get('id')}: B-roll '{bp.name}' is {bw}x{bh} — softness jump after {a_max}px A-roll.")
    return warnings


def apply_human_realism_pass(plan: dict[str, Any], *, sample_palette: bool = True) -> dict[str, Any]:
    """
    Mutate and return `plan` with human-editor restraint, organic variation,
    natural audio imperfection, meaning-driven captions, and skin-safe grading.
    """
    und = plan.get("understanding") or {}
    st = plan.get("settings") or {}
    sb = plan.get("storyboard") or []
    dur = max(1.0, float(und.get("duration_sec") or 15.0))
    face_detected = bool(und.get("face_box"))

    # 1. Human voice & pacing imperfection defaults
    aud = st.setdefault("audio", {})
    aud["rnnoise_wet_dry"] = 0.68  # Keep natural air & warmth — never 100% watery robot!
    aud["keep_natural_breaths_ms"] = 180
    aud["speech_tail_pad_ms"] = 95
    aud["reaction_hold_sec"] = 0.55
    aud["sfx_variation"] = True

    # 2. Skin-safe color grading (dynamic LUT blend, never 100% baked orange/teal!)
    col = st.setdefault("color_and_clarity", {})
    col["lut_strength"] = round(min(0.65, float(col.get("lut_strength") or 0.52)), 2)
    col["skin_safe_sharpening"] = True
    if face_detected and float(col.get("clarity") or 0.14) > 0.15:
        col["clarity"] = 0.14  # Protect close-up skin pores from harsh CAS over-sharpening

    # 3. Restraint budget on transitions (~80% clean straight hard cuts!)
    max_opt_tx = max(1, int(dur // 14)) if dur >= 14 else 1
    opt_used = 0
    prev_sfx = ""
    prev_drift = 0

    for i, b in enumerate(sb):
        bid = str(b.get("id") or f"B{i + 1:02d}")
        role = str(b.get("role") or "")
        tx = b.setdefault("transition_in", {})
        cam = b.setdefault("camera", {})
        cap = b.setdefault("captions", {})
        anim = b.setdefault("animation", {})

        # Save optical transitions only for meaningful chapter/proof/CTA shifts within budget
        if i == 0:
            tx["xfade"] = "none"
            tx["optical_kind"] = "none"
            tx["duration_sec"] = 0.0
        else:
            is_major_shift = role in ("proof", "offer", "cta") or bool((b.get("broll") or {}).get("enabled"))
            if is_major_shift and opt_used < max_opt_tx:
                opt_used += 1
                # Subtle organic duration variance
                base_d = float(tx.get("duration_sec") or 0.34)
                tx["duration_sec"] = round(max(0.24, min(0.55, base_d + _det_unit(f"{bid}:txd") * 0.05)), 2)
            else:
                tx["xfade"] = "hard_cut"
                tx["optical_kind"] = "none"
                tx["duration_sec"] = 0.0
                tx["sfx_cue"] = "none"

        # Break robotic alternating camera drift & hold real stillness on serious beats
        if role in ("proof", "offer", "cta"):
            cam["style"] = "calm_tripod"
            cam["drift_x"] = 0
            cam["zoom_to"] = 1.00
            cam["stillness_hold_sec"] = 0.55
            prev_drift = 0
        elif i > 0 and prev_drift != 0 and cam.get("drift_x", 0) == -prev_drift:
            # Break mechanical left -> right -> left ping-pong with a grounded centered hold
            cam["drift_x"] = 0
            cam["zoom_to"] = round(min(1.04, float(cam.get("zoom_to") or 1.03)), 3)
            prev_drift = 0
        else:
            prev_drift = int(cam.get("drift_x") or 0)

        # Deterministic human timing jitter (±35-70ms) + varied easing curve
        jitter_ms = int(round(_det_unit(f"{bid}:jit") * 62))
        anim["entry_jitter_ms"] = jitter_ms
        anim["ease"] = EASE_POOL[int((abs(_det_unit(f"{bid}:ease")) * len(EASE_POOL)) % len(EASE_POOL))]

        # Meaning-based caption highlights (zero boring adverb pops!)
        cap["highlight_words"] = pick_meaning_keywords(str(b.get("spoken_text") or ""), limit=2)
        cap["meaning_highlights_only"] = True

        # Quiet reaction hold on closing/punchline beat
        if i == len(sb) - 1 or role in ("proof", "cta"):
            b["reaction_hold_sec"] = 0.55

        # Subtle SFX rotation + pitch/gain randomization metadata
        cue = str(tx.get("sfx_cue") or "none")
        if cue != "none":
            if cue == prev_sfx:
                cue = f"{cue}_alt"
                tx["sfx_cue"] = cue
            prev_sfx = cue
            tx["sfx_variation"] = {
                "gain_jitter_db": round(_det_unit(f"{bid}:gain") * 1.4, 2),
                "pitch_pct": round(_det_unit(f"{bid}:pitch") * 3.8, 1),
                "hpf_hz": 120 + int(abs(_det_unit(f"{bid}:hpf")) * 90),
            }

    # 4. Footage-native accent palette sampling (replaces generic neon yellow!)
    vp = Path(str(und.get("source_path") or "")) if und.get("source_path") else None
    palette = sample_footage_palette(vp) if sample_palette else {"sampled": False, "accent_hex": DEFAULT_EDITORIAL_ACCENT, "source": "skipped"}
    if palette.get("sampled"):
        st.setdefault("captions", {})["accent_hex"] = palette["accent_hex"]

    # 5. Update sound_design cues if present to mirror restraint budget & SFX drift
    snd = plan.get("sound_design")
    if isinstance(snd, dict):
        snd["room_tone_bed"] = {
            "enabled": True,
            "level_dbfs": -41.0,
            "purpose": "Keeps organic room air alive across tight cuts (anti-robotic silence).",
        }
        snd["sfx_variation_enabled"] = True

    # 6. Attach realism metadata & refresh audit
    plan["human_realism_policy"] = {
        "restraint_mode": True,
        "max_optical_transitions": max_opt_tx,
        "optical_transitions_kept": opt_used,
        "straight_cut_ratio": round(1.0 - (opt_used / max(1, len(sb) - 1)), 2) if len(sb) > 1 else 1.0,
        "rnnoise_wet_dry": aud["rnnoise_wet_dry"],
        "keep_natural_breaths_ms": aud["keep_natural_breaths_ms"],
        "speech_tail_pad_ms": aud["speech_tail_pad_ms"],
        "reaction_hold_sec": aud["reaction_hold_sec"],
        "lut_strength": col["lut_strength"],
        "skin_safe_sharpening": col["skin_safe_sharpening"],
        "meaning_highlights_only": True,
        "footage_palette": palette,
    }
    plan["human_realism"] = audit_human_realism(plan)
    return plan


def audit_human_realism(plan: dict[str, Any]) -> dict[str, Any]:
    """
    Score how human-edited (not AI-templated) a plan looks on a 0–100 scale.
    Returns exact `ai_tells[]`, `passes[]`, and `fixes[]`.
    """
    und = plan.get("understanding") or {}
    st = plan.get("settings") or {}
    aud = st.get("audio") or {}
    col = st.get("color_and_clarity") or {}
    sb = plan.get("storyboard") or []
    dur_min = max(0.25, float(und.get("duration_sec") or 15.0) / 60.0)

    score = 100
    tells: list[str] = []
    passes: list[str] = []
    fixes: list[str] = []

    # 1. Metronome pacing check (duration variance)
    durs = [max(0.5, float(b.get("duration") or (float(b.get("end", 0)) - float(b.get("start", 0))))) for b in sb]
    if len(durs) >= 3:
        mean_d = statistics.mean(durs)
        cv = statistics.pstdev(durs) / max(0.1, mean_d)
        if cv < 0.14:
            score -= 12
            tells.append(f"Metronome beat pacing (duration CV={cv:.2f} — beats feel identically timed).")
            fixes.append("Vary beat lengths naturally (fast hook, longer uninterrupted story beat, tight payoff).")
        else:
            passes.append(f"Organic pacing variance (CV={cv:.2f}).")

    # 2. Transition / whoosh spam check
    opt_count = sum(1 for b in sb[1:] if str((b.get("transition_in") or {}).get("optical_kind") or "none") != "none")
    tx_per_min = opt_count / dur_min
    if opt_count >= 2 and tx_per_min > 5.0:
        score -= 18
        tells.append(f"Transition overuse ({opt_count} optical transitions, {tx_per_min:.1f}/min — AI whoosh-spam tell).")
        fixes.append("Run `ovs.py ai-tell-check --plan <plan> --apply` to keep ~80% invisible straight cuts.")
    else:
        passes.append(f"Restrained transitions ({opt_count} optical, {tx_per_min:.1f}/min).")

    # 3. Repeated identical SFX check
    sfx_list = [str((b.get("transition_in") or {}).get("sfx_cue") or "none") for b in sb[1:]]
    sfx_non_none = [s for s in sfx_list if s != "none"]
    if len(sfx_non_none) >= 2 and len(set(sfx_non_none)) < len(sfx_non_none) and not aud.get("sfx_variation"):
        score -= 10
        tells.append("Repeated identical SFX cues without pitch/gain randomization.")
        fixes.append("Enable SFX variation pool (±1.4 dB gain, ±4% pitch drift).")
    else:
        passes.append("No robotic identical SFX repetition detected.")

    # 4. Rigid alternating camera ping-pong check
    drifts = [int((b.get("camera") or {}).get("drift_x") or 0) for b in sb]
    ping_pongs = sum(1 for i in range(2, len(drifts)) if drifts[i] != 0 and drifts[i] == -drifts[i - 1] and drifts[i - 1] == -drifts[i - 2])
    if ping_pongs >= 1:
        score -= 10
        tells.append(f"Mechanical left->right->left camera drift pattern ({ping_pongs}x).")
        fixes.append("Break alternating drift with locked stillness on proof/offer/CTA beats.")
    else:
        passes.append("Natural camera movement & stillness balance.")

    # 5. Boring adverb caption highlight check
    boring_hits: list[str] = []
    for b in sb:
        for hw in ((b.get("captions") or {}).get("highlight_words") or []):
            if re.sub(r"\W", "", str(hw)).lower() in BORING_LONG_WORDS:
                boring_hits.append(str(hw))
    if boring_hits:
        score -= 12
        tells.append(f"Captions highlight low-meaning/long words ({', '.join(sorted(set(boring_hits))[:4])}).")
        fixes.append("Use meaning-based caption emphasis (numbers, contrasts, outcomes only).")
    else:
        passes.append("Caption highlights target meaningful words only.")

    # 6. Voice robotization / breath / tail check
    wet_dry = float(aud.get("rnnoise_wet_dry") if aud.get("rnnoise_wet_dry") is not None else 1.0)
    if wet_dry >= 0.95:
        score -= 10
        tells.append("RNNoise wet/dry at 100% — risk of watery/robotic processed voice.")
        fixes.append("Blend RNNoise at 0.65–0.75 wet/dry and keep 150–250ms natural breaths.")
    else:
        passes.append(f"Natural voice blend (RNNoise wet/dry={wet_dry:.2f}, breaths={aud.get('keep_natural_breaths_ms', 0)}ms).")

    # 7. Skin-safe LUT & sharpening check
    lut_str = float(col.get("lut_strength") if col.get("lut_strength") is not None else 1.0)
    clarity = float(col.get("clarity") or 0.14)
    if lut_str >= 0.90:
        score -= 8
        tells.append(f"Heavy baked LUT strength ({lut_str:.2f}) — can turn skin artificial.")
        fixes.append("Cap dynamic LUT blend to 0.45–0.65 for natural skin tones.")
    elif und.get("face_box") and clarity > 0.18 and not col.get("skin_safe_sharpening"):
        score -= 6
        tells.append(f"Aggressive CAS sharpening ({clarity:.2f}) on close-up face.")
        fixes.append("Cap CAS <= 0.14 and protect skin tones.")
    else:
        passes.append(f"Skin-safe grade (LUT={lut_str:.2f}, clarity={clarity:.2f}).")

    # 8. B-roll continuity check
    br_warn = check_broll_continuity(plan)
    if br_warn:
        score -= min(15, 5 * len(br_warn))
        tells.extend(br_warn)
        fixes.append("Match B-roll FPS & >=1080p sharpness before cutting from 4K/60fps A-roll.")

    # 9. Identical ease check
    eases = {str((b.get("animation") or {}).get("ease") or "") for b in sb if (b.get("animation") or {}).get("ease")}
    if len(sb) >= 4 and len(eases) <= 1:
        score -= 6
        tells.append("All beats share the exact same animation easing curve.")
        fixes.append("Vary settle easing slightly and add deterministic ±35–70ms timing jitter.")

    score = max(0, min(100, int(round(score))))
    verdict = (
        "indistinguishable" if score >= 88
        else ("natural" if score >= 74 else ("slightly_ai" if score >= 55 else "obvious_ai"))
    )
    return {
        "human_realism_score": score,
        "verdict": verdict,
        "ai_tell_count": len(tells),
        "ai_tells": tells,
        "passes": passes,
        "fixes": fixes,
    }


def write_realism_report(report: dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "HUMAN_REALISM_REPORT.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = [
        f"# Human-Realism / AI-Tell Report — `{report['human_realism_score']}/100` (`{report['verdict'].upper()}`)",
        "",
        "## AI Tells Flagged",
    ] + ([f"- {t}" for t in report["ai_tells"]] or ["- None — edit feels organic and human-cut!"]) + [
        "",
        "## Passed Checks",
    ] + [f"- {p}" for p in report["passes"]]
    if report["fixes"]:
        lines += ["", "## Recommended Fixes"] + [f"- {f}" for f in report["fixes"]]
    (out_dir / "HUMAN_REALISM_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.4 — Human-Realism / AI-Tell Auditor & Humanizer.")
    ap.add_argument("--plan", required=True, help="Path to pre_edit_plan.json")
    ap.add_argument("--apply", action="store_true", help="Apply restraint, human imperfection, meaning highlights & skin-safe policy to the plan")
    ap.add_argument("--out-dir", default="", help="Optional directory to write HUMAN_REALISM_REPORT.{json,md}")
    ap.add_argument("--no-palette", action="store_true", help="Skip frame accent palette sampling")
    args = ap.parse_args()

    pp = Path(args.plan).resolve()
    plan = json.loads(pp.read_text(encoding="utf-8-sig"))
    if args.apply:
        apply_human_realism_pass(plan, sample_palette=not args.no_palette)
        pp.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        report = plan["human_realism"]
    else:
        report = audit_human_realism(plan)

    if args.out_dir:
        write_realism_report(report, Path(args.out_dir))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
