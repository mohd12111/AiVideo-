#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Platform Publish Pack Generator.

100% local, zero AI tokens, zero fabricated claims.
From one approved `pre_edit_plan.json`, generates:
  - `subtitles.srt` & `subtitles.vtt` (clean accessibility captions from real spoken beats)
  - `youtube_chapters.txt` (exact timestamped chapters starting at 00:00)
  - `PLATFORM_COPY.md` (grounded caption/description + hook title variants from real script only!)
  - `PUBLISH_MANIFEST.json`

Usage:
  python ovs.py publish-pack --plan <pre_edit_plan.json> --out-dir out/publish_pack
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _fmt_srt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000.0))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt_ts(sec: float) -> str:
    return _fmt_srt_ts(sec).replace(",", ".")


def _fmt_chap_ts(sec: float) -> str:
    s = int(max(0, round(sec)))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def build_publish_pack(plan: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sb = plan.get("storyboard") or []
    title = str(plan.get("title") or "Video")
    cta = str(((plan.get("settings") or {}).get("pacing_and_export") or {}).get("endcard_cta") or "").strip()
    keywords = list(((plan.get("script_analysis") or {}).get("keywords")) or [])

    # 1. SRT & VTT
    srt_lines: list[str] = []
    vtt_lines: list[str] = ["WEBVTT", ""]
    idx = 1
    for b in sb:
        txt = str(b.get("spoken_text") or "").strip()
        if not txt:
            continue
        st, en = float(b.get("start") or 0.0), float(b.get("end") or 0.0)
        srt_lines += [str(idx), f"{_fmt_srt_ts(st)} --> {_fmt_srt_ts(en)}", txt, ""]
        vtt_lines += [f"{_fmt_vtt_ts(st)} --> {_fmt_vtt_ts(en)}", txt, ""]
        idx += 1
    srt_p = out_dir / "subtitles.srt"
    vtt_p = out_dir / "subtitles.vtt"
    srt_p.write_text("\n".join(srt_lines), encoding="utf-8")
    vtt_p.write_text("\n".join(vtt_lines), encoding="utf-8")

    # 2. YouTube chapters
    chap_lines = [
        f"{_fmt_chap_ts(0.0 if i == 0 else float(b.get('start') or 0.0))} {str(b.get('title') or b.get('role') or f'Beat {i+1}').strip()}"
        for i, b in enumerate(sb)
    ]
    chap_p = out_dir / "youtube_chapters.txt"
    chap_p.write_text("\n".join(chap_lines) + "\n", encoding="utf-8")

    # 3. Grounded platform copy (zero fabricated claims!)
    hook_variants = ((plan.get("retention") or {}).get("ab_hook_variants")) or []
    hashtags = " ".join(f"#{k}" for k in keywords[:5])
    copy_lines = [
        f"# Platform Publish Copy — {title}",
        "",
        "## Title / Hook Line Variants (Grounded in Real Script)",
    ] + ([f"- **Hook {v['variant']} ({v['strategy']}):** {v['spoken_line']}" for v in hook_variants] or [f"- {title}"]) + [
        "",
        "## Short Description",
        str((sb[0].get("spoken_text") if sb else title) or title),
    ]
    if cta:
        copy_lines += ["", f"**CTA:** {cta}"]
    if hashtags:
        copy_lines += ["", hashtags]
    copy_lines += ["", "## Chapters", *chap_lines]
    copy_p = out_dir / "PLATFORM_COPY.md"
    copy_p.write_text("\n".join(copy_lines) + "\n", encoding="utf-8")

    manifest = {
        "title": title,
        "subtitle_cues": idx - 1,
        "chapters": len(chap_lines),
        "files": {
            "srt": str(srt_p.resolve()),
            "vtt": str(vtt_p.resolve()),
            "chapters": str(chap_p.resolve()),
            "platform_copy": str(copy_p.resolve()),
        },
    }
    (out_dir / "PUBLISH_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Platform Publish Pack Generator.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    res = build_publish_pack(plan, Path(args.out_dir))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
