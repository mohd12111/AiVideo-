#!/usr/bin/env python3
"""Open Video Studio — Playwright Real-Page Capture ('Film the Page').

Records smooth eased scroll/zoom sweeps of real websites or local HTML pages
instead of pasting flat static screenshots. Pattern adapted from Apache-2.0
Vincentwei1021/video-shotcraft into standalone Python/Playwright/FFmpeg.

CLI:
  python ovs.py web-capture --url https://example.com --out capture.mp4
                            [--width 1080 --height 1920 --fps 24 --duration 6]
                            [--selector ".hero"] [--scroll-px 1400] [--manifest out.json]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def build_capture_plan(
    url: str,
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
    duration_sec: float = 6.0,
    scroll_px: int = 1200,
    selector: str = "",
) -> dict[str, Any]:
    if duration_sec <= 0 or fps <= 0:
        raise ValueError("duration_sec and fps must be > 0")
    frames = max(1, int(round(duration_sec * fps)))
    return {
        "url": url,
        "viewport": {"width": int(width), "height": int(height)},
        "fps": int(fps),
        "duration_sec": float(duration_sec),
        "total_frames": frames,
        "scroll_px": max(0, int(scroll_px)),
        "selector": selector.strip(),
        "easing": "cubic_ease_in_out",
    }


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def capture_page(
    url: str,
    out_mp4: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
    duration_sec: float = 6.0,
    scroll_px: int = 1200,
    selector: str = "",
    manifest_out: Path | None = None,
) -> dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Install with: pip install playwright && playwright install chromium"
        ) from exc

    plan = build_capture_plan(
        url=url, width=width, height=height, fps=fps,
        duration_sec=duration_sec, scroll_px=scroll_px, selector=selector,
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    measured_box: dict[str, Any] | None = None

    ff = subprocess.Popen([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe", "-framerate", str(plan["fps"]), "-i", "-",
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-movflags", "+faststart",
        str(out_mp4),
    ], stdin=subprocess.PIPE)
    assert ff.stdin is not None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport=plan["viewport"], device_scale_factor=1)
            page.goto(url, wait_until="networkidle", timeout=45000)
            page.wait_for_timeout(400)
            max_scroll = int(page.evaluate("Math.max(0, document.documentElement.scrollHeight - window.innerHeight)"))
            target_scroll = min(plan["scroll_px"], max_scroll) if plan["scroll_px"] > 0 else max_scroll
            if plan["selector"]:
                loc = page.locator(plan["selector"]).first
                if loc.count() > 0:
                    measured_box = loc.bounding_box()
                    if measured_box:
                        target_scroll = min(max_scroll, max(0, int(measured_box["y"] - height * 0.25)))
            plan["measured_max_scroll"] = max_scroll
            plan["measured_selector_box"] = measured_box
            plan["effective_scroll_px"] = target_scroll

            total = plan["total_frames"]
            for i in range(total):
                progress = _ease_in_out(i / max(1, total - 1))
                y = int(round(target_scroll * progress))
                page.evaluate(f"window.scrollTo(0, {y})")
                ff.stdin.write(page.screenshot(type="jpeg", quality=90))
            browser.close()
    finally:
        ff.stdin.close()
        ff.wait()

    if ff.returncode != 0:
        raise RuntimeError(f"FFmpeg exited with code {ff.returncode}")

    plan["output_mp4"] = str(out_mp4)
    if manifest_out is not None:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Playwright real-page capture ('film the page')")
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--duration", type=float, default=6.0)
    ap.add_argument("--scroll-px", type=int, default=1200)
    ap.add_argument("--selector", default="")
    ap.add_argument("--manifest", type=Path, default=None)
    args = ap.parse_args()
    try:
        res = capture_page(
            url=args.url, out_mp4=args.out, width=args.width, height=args.height,
            fps=args.fps, duration_sec=args.duration, scroll_px=args.scroll_px,
            selector=args.selector, manifest_out=args.manifest,
        )
    except Exception as exc:
        print(f"WEB_CAPTURE_ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"WEB_CAPTURE_OK: {res['output_mp4']} ({res['total_frames']} frames, scroll={res['effective_scroll_px']}px)")


if __name__ == "__main__":
    main()
