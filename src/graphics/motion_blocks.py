#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Script-Driven Inline SVG/GSAP Motion Blocks.

100% local, zero AI tokens, zero fabricated claims.
Turns real spoken numbers, steps, and key lines from `pre_edit_plan.json` into
editable, footage-palette-matched HTML/SVG/GSAP blocks ready for HyperFrames
`compositions/motion_elements.html`:
  - `stat_counter`   -> Animated odometer-style SVG ring + numeric callout
  - `step_tracker`   -> Clean horizontal progress step pill
  - `price_anchor`   -> Editorial hairline value card (real spoken text only!)
  - `quote_pull`     -> Minimal serif quote strip with breathing rule
  - `mini_bar_chart` -> Animated SVG bars when 2+ real numeric values appear

Usage:
  python ovs.py motion-blocks --plan <pre_edit_plan.json> [--out blocks.html]
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any


def _first_number(val: str) -> str:
    m = re.search(r"\d+(?:[.,]\d+)?%?", str(val or ""))
    return m.group(0) if m else ""


def build_motion_blocks_from_plan(
    plan: dict[str, Any],
    *,
    stage_w: int = 1080,
    stage_h: int = 1920,
    accent_hex: str = "#e8d2a6",
    top_pad_px: int = 260,
) -> tuple[str, str]:
    """Return `(html_snippets, gsap_tweens)` strictly from real spoken plan beats."""
    sb = plan.get("storyboard") or []
    is_vert = stage_h > stage_w
    html_parts: list[str] = []
    tweens: list[str] = []

    step_idx = 0
    total_steps = max(1, sum(1 for b in sb if b.get("role") == "demo_steps"))

    for i, b in enumerate(sb):
        if i == 0:
            continue  # Hero card already covers opening hook
        st = float(b.get("start") or 0.0) + 0.16
        en = float(b.get("end") or st + 2.5)
        jitter = float((b.get("animation") or {}).get("entry_jitter_ms") or 0.0) / 1000.0
        st = round(max(0.1, st + jitter), 3)
        dur = round(min(3.4, max(1.1, en - st - 0.35)), 2)
        ease = str((b.get("animation") or {}).get("ease") or "power3.out")
        if ease.startswith("cubic-bezier"):
            ease = "power3.out"

        nums = [str(n) for n in (b.get("real_numbers") or []) if _first_number(str(n))]
        role = str(b.get("role") or "")
        title = html.escape(str(b.get("title") or "")[:38])
        bid = f"mb_{i}"
        iid = f"mb_in_{i}"

        if len(nums) >= 2 and role in ("proof", "offer", "benefit"):
            # Animated SVG comparison bars strictly from the real spoken numbers
            vals = []
            for raw in nums[:2]:
                nm = re.search(r"\d+(?:\.\d+)?", raw)
                vals.append((raw, float(nm.group(0)) if nm else 1.0))
            vmax = max(1.0, max(v for _, v in vals))
            w0 = int(round(100 * vals[0][1] / vmax))
            w1 = int(round(100 * vals[1][1] / vmax))
            html_parts.append(
                f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                f'      <div id="{iid}" class="mb-card mb-bars" style="top:{top_pad_px}px;">\n'
                f'        <div class="mb-eyebrow">{title}</div>\n'
                f'        <svg viewBox="0 0 320 68" width="{320 if is_vert else 360}" height="68">\n'
                f'          <rect x="0" y="6" width="320" height="16" rx="8" fill="rgba(255,255,255,0.12)" />\n'
                f'          <rect id="{bid}_b0" x="0" y="6" width="{int(3.2 * w0)}" height="16" rx="8" fill="{html.escape(accent_hex)}" />\n'
                f'          <rect x="0" y="38" width="320" height="16" rx="8" fill="rgba(255,255,255,0.12)" />\n'
                f'          <rect id="{bid}_b1" x="0" y="38" width="{int(3.2 * w1)}" height="16" rx="8" fill="#ffffff" fill-opacity="0.72" />\n'
                f'        </svg>\n'
                f'        <div class="mb-caption">{html.escape(vals[0][0])} · {html.escape(vals[1][0])}</div>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#{iid}", {{ y: 18, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.30, ease: "{ease}" }}, {st:.3f});')
            tweens.append(f'tl.fromTo("#{bid}_b0", {{ scaleX: 0, transformOrigin: "0% 50%" }}, {{ scaleX: 1, duration: 0.45, ease: "power2.out" }}, {st + 0.10:.3f});')
            tweens.append(f'tl.fromTo("#{bid}_b1", {{ scaleX: 0, transformOrigin: "0% 50%" }}, {{ scaleX: 1, duration: 0.45, ease: "power2.out" }}, {st + 0.18:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ y: -10, opacity: 0, duration: 0.22, ease: "power2.in" }}, {st + dur - 0.24:.3f});')
        elif nums and role in ("proof", "benefit", "offer"):
            stat = html.escape(nums[0])
            html_parts.append(
                f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                f'      <div id="{iid}" class="mb-card mb-stat" style="top:{top_pad_px}px;">\n'
                f'        <svg viewBox="0 0 64 64" width="58" height="58">\n'
                f'          <circle cx="32" cy="32" r="26" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="4" />\n'
                f'          <circle id="{bid}_ring" cx="32" cy="32" r="26" fill="none" stroke="{html.escape(accent_hex)}" stroke-width="4" stroke-linecap="round" stroke-dasharray="163" stroke-dashoffset="36" transform="rotate(-90 32 32)" />\n'
                f'        </svg>\n'
                f'        <div><div class="mb-num">{stat}</div><div class="mb-eyebrow">{title}</div></div>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#{iid}", {{ x: -20, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.30, ease: "{ease}" }}, {st:.3f});')
            tweens.append(f'tl.fromTo("#{bid}_ring", {{ strokeDashoffset: 163 }}, {{ strokeDashoffset: 36, duration: 0.60, ease: "power2.out" }}, {st + 0.08:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, y: -8, duration: 0.22, ease: "power2.in" }}, {st + dur - 0.24:.3f});')
        elif role == "demo_steps":
            step_idx += 1
            html_parts.append(
                f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                f'      <div id="{iid}" class="mb-card mb-step" style="top:{top_pad_px}px;">\n'
                f'        <span class="mb-step-num" style="color:{html.escape(accent_hex)};">STEP {step_idx:02d}/{total_steps:02d}</span>\n'
                f'        <span class="mb-step-title">{title}</span>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#{iid}", {{ x: -22, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.28, ease: "{ease}" }}, {st:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, x: 10, duration: 0.22, ease: "power2.in" }}, {st + dur - 0.24:.3f});')
        elif role == "problem":
            spoken_low = str(b.get("spoken_text") or "").lower()
            is_reject = any(k in spoken_low for k in ("stop", "don't", "dont", "never", "fail", "wrong", "mistake", "not the"))
            is_cam_pain = any(k in spoken_low for k in ("camera", "record", "video", "film", "shoot", "content", "screen"))
            is_q = "?" in spoken_low
            if is_reject:
                html_parts.append(
                    f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                    f'      <div id="{iid}" class="mb-card mb-slash" style="top:{top_pad_px}px;">\n'
                    f'        <span class="mb-slash-text">{title}</span>\n'
                    f'        <svg class="mb-slash-svg" viewBox="0 0 260 44" preserveAspectRatio="none"><line id="{bid}_ln" x1="4" y1="36" x2="256" y2="8" stroke="#ef4444" stroke-width="5" stroke-linecap="round" stroke-dasharray="260" stroke-dashoffset="260" /></svg>\n'
                    f'      </div>\n'
                    f'    </div>'
                )
                tweens.append(f'tl.fromTo("#{iid}", {{ y: 12, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.24, ease: "{ease}" }}, {st:.3f});')
                tweens.append(f'tl.fromTo("#{bid}_ln", {{ strokeDashoffset: 260 }}, {{ strokeDashoffset: 0, duration: 0.34, ease: "power2.out" }}, {st + 0.16:.3f});')
                tweens.append(f'tl.to("#{iid}", {{ opacity: 0, duration: 0.20, ease: "power2.in" }}, {st + dur - 0.22:.3f});')
            elif is_q:
                html_parts.append(
                    f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                    f'      <div id="{iid}" class="mb-card mb-alert" style="top:{top_pad_px}px;">\n'
                    f'        <span class="mb-alert-dot" aria-hidden="true">!</span>\n'
                    f'        <span class="mb-step-title">{title}</span>\n'
                    f'      </div>\n'
                    f'    </div>'
                )
                tweens.append(f'tl.fromTo("#{iid}", {{ y: 16, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.28, ease: "{ease}" }}, {st:.3f});')
                tweens.append(f'tl.to("#{iid}", {{ opacity: 0, y: -8, duration: 0.20, ease: "power2.in" }}, {st + dur - 0.22:.3f});')
            elif is_cam_pain:
                html_parts.append(
                    f'    <div id="{bid}" class="clip mb-slot mb-rec-wrap" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                    f'      <div id="{iid}" class="mb-rec">\n'
                    f'        <span class="mb-rec-dot" aria-hidden="true"></span><span>REC</span>\n'
                    f'      </div>\n'
                    f'    </div>'
                )
                tweens.append(f'tl.fromTo("#{iid}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.22 }}, {st:.3f});')
                tweens.append(f'tl.to("#{iid}", {{ opacity: 0, duration: 0.20 }}, {st + dur - 0.22:.3f});')
        elif role in ("benefit", "offer"):
            raw_parts = [p.strip(" .!?") for p in re.split(r",|•|\|", str(b.get("spoken_text") or "")) if p.strip(" .!?")]
            if len(raw_parts) >= 2:
                pills_html = "".join(
                    f'<span class="mb-pill{" mb-pill-acc" if idx % 2 == 0 else ""}" style="{"background:" + html.escape(accent_hex) + ";color:#0c1018;" if idx % 2 == 0 else ""}">{html.escape(p[:24])}</span>'
                    for idx, p in enumerate(raw_parts[:3])
                )
                html_parts.append(
                    f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                    f'      <div id="{iid}" class="mb-pill-stack" style="top:{top_pad_px}px;">{pills_html}</div>\n'
                    f'    </div>'
                )
                tweens.append(f'tl.fromTo("#{iid} .mb-pill", {{ y: 12, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.26, stagger: 0.14, ease: "{ease}" }}, {st:.3f});')
                tweens.append(f'tl.to("#{iid}", {{ opacity: 0, y: -8, duration: 0.20, ease: "power2.in" }}, {st + dur - 0.22:.3f});')
        elif role == "cta":
            html_parts.append(
                f'    <div id="{bid}" class="clip mb-slot" data-start="{st:.3f}" data-duration="{dur:.2f}" data-track-index="2">\n'
                f'      <div id="{iid}" class="mb-oval-wrap" style="top:{top_pad_px}px;">\n'
                f'        <svg class="mb-oval-svg" viewBox="0 0 340 84" preserveAspectRatio="none"><ellipse id="{bid}_ov" cx="170" cy="42" rx="162" ry="34" fill="none" stroke="{html.escape(accent_hex)}" stroke-width="4" stroke-dasharray="760" stroke-dashoffset="760" /></svg>\n'
                f'        <span class="mb-step-title">{title}</span>\n'
                f'      </div>\n'
                f'    </div>'
            )
            tweens.append(f'tl.fromTo("#{iid}", {{ opacity: 0, scale: 0.96 }}, {{ opacity: 1, scale: 1, duration: 0.26, ease: "{ease}" }}, {st:.3f});')
            tweens.append(f'tl.fromTo("#{bid}_ov", {{ strokeDashoffset: 760 }}, {{ strokeDashoffset: 0, duration: 0.55, ease: "power2.out" }}, {st + 0.10:.3f});')
            tweens.append(f'tl.to("#{iid}", {{ opacity: 0, duration: 0.20, ease: "power2.in" }}, {st + dur - 0.22:.3f});')

    return "\n".join(html_parts), "\n".join("    " + tw for tw in tweens)


def build_css() -> str:
    return (
        ".mb-slot { position: absolute; left: 5.5%; right: 5.5%; pointer-events: none; }\n"
        ".mb-card { position: absolute; left: 0; display: inline-flex; align-items: center; gap: 16px; "
        "background: rgba(11,15,24,0.82); border: 1.5px solid rgba(255,255,255,0.16); border-radius: 16px; "
        "padding: 14px 22px; box-shadow: 0 14px 36px rgba(0,0,0,0.42); }\n"
        ".mb-bars { flex-direction: column; align-items: flex-start; gap: 8px; }\n"
        ".mb-num { font-size: 38px; font-weight: 900; color: #fff; line-height: 1.0; letter-spacing: -0.02em; }\n"
        ".mb-eyebrow { font-size: 20px; font-weight: 700; color: rgba(241,245,249,0.86); letter-spacing: 0.04em; text-transform: uppercase; }\n"
        ".mb-caption { font-size: 18px; font-weight: 600; color: rgba(241,245,249,0.75); }\n"
        ".mb-step-num { font-size: 18px; font-weight: 800; letter-spacing: 0.1em; }\n"
        ".mb-step-title { font-size: 26px; font-weight: 800; color: #fff; }\n"
        ".mb-slash { position: relative; padding: 12px 24px; }\n"
        ".mb-slash-text { font-size: 28px; font-weight: 800; color: #fff; }\n"
        ".mb-slash-svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }\n"
        ".mb-alert { border-color: rgba(239,68,68,0.48); background: rgba(17,24,39,0.86); }\n"
        ".mb-alert-dot { width: 28px; height: 28px; border-radius: 50%; background: #ef4444; color: #fff; font-weight: 900; font-size: 18px; display: inline-flex; align-items: center; justify-content: center; flex: none; }\n"
        ".mb-rec-wrap { top: 4.5%; }\n"
        ".mb-rec { display: inline-flex; align-items: center; gap: 10px; font-size: 20px; font-weight: 800; letter-spacing: 0.14em; color: #fff; background: rgba(0,0,0,0.45); padding: 6px 14px; border-radius: 999px; }\n"
        ".mb-rec-dot { width: 12px; height: 12px; border-radius: 50%; background: #ef4444; }\n"
        ".mb-pill-stack { position: absolute; left: 0; display: flex; flex-wrap: wrap; gap: 10px; max-width: 92%; }\n"
        ".mb-pill { font-size: 22px; font-weight: 700; color: #fff; border: 1.5px solid rgba(255,255,255,0.45); background: rgba(15,23,42,0.72); border-radius: 999px; padding: 8px 18px; }\n"
        ".mb-pill-acc { border-color: transparent; }\n"
        ".mb-oval-wrap { position: relative; display: inline-flex; align-items: center; justify-content: center; padding: 18px 34px; }\n"
        ".mb-oval-svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Script-Driven SVG/GSAP Motion Blocks.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    accent = str(((plan.get("settings") or {}).get("captions") or {}).get("accent_hex") or "#e8d2a6")
    html_s, js_s = build_motion_blocks_from_plan(plan, accent_hex=accent)
    doc = f"<style>\n{build_css()}</style>\n{html_s}\n<script>\n{js_s}\n</script>\n"
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(doc, encoding="utf-8")
        print(f"MOTION_BLOCKS_OK: {op}")
    else:
        print(doc)


if __name__ == "__main__":
    main()
