#!/usr/bin/env python3
"""
Open Video Studio v8.0.0 — Agent-First Headless Produce Engine.
Single-command CLI designed for Antigravity, VS Code, Claude Code, Cursor & Terminal.
Zero browser UI, zero web server, zero ports — 100% pure video production quality!

Features:
  - Guaranteed non-destructive v1 -> v2 -> v3 auto-versioning (never overwrites!)
  - Automatic client brand.json & learned_style.json loading
  - Dynamic Auto Multi-Mix (per-scene caption styles, placements, camera & transitions)
  - Spatial captions (behind_actor rembg ONNX, curved_arc, above_head YuNet, side_callout)
  - RNNoise neural voice repair + librosa BPM + ducked music + SFX + loudnorm
  - 5 active stock sources (Coverr, Unsplash, Openverse, Wikimedia, NASA)
  - 7-Agent Self-Healing Crew + deterministic QA gates (sharpness, exposure, LUFS)
  - Generates a labeled 6-frame QA Contact Sheet so Antigravity inspects REAL output frames!

Usage:
  python ovs.py produce --video clients/acme/01_raw_uploads/ep01/raw.mp4 --prompt "Viral Hormozi Reel"
  python ovs.py produce --video raw.mp4 --prompt "Clean Apple keynote" --mode final --caption glass_pill
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC / "core"))
sys.path.insert(0, str(SRC / "graphics"))
sys.path.insert(0, str(SRC / "agency"))

import agent_crew  # noqa: E402
import brand_kit  # noqa: E402
import cinematography_qa  # noqa: E402
import creative_presets  # noqa: E402
from paths import resolve_project  # noqa: E402
import style_learner  # noqa: E402
import versioning  # noqa: E402
import vision_reviewer  # noqa: E402

LUTS_DIR = ROOT / "assets" / "luts"


def _infer_client_episode(video_path: Path) -> tuple[str, str]:
    """Infer `(client_slug, episode_name)` from canonical `clients/<client>/.../<ep>/file.mp4`."""
    try:
        rel = video_path.resolve().relative_to(ROOT / "clients")
        parts = rel.parts
        client = parts[0] if len(parts) >= 1 else "default_client"
        # e.g. clients/<client>/01_raw_uploads/<episode>/file.mp4
        if len(parts) >= 4 and parts[1] in ("01_raw_uploads", "03_final_deliveries"):
            return client, parts[2]
        if len(parts) >= 5 and parts[1] == "02_auto_workspace":
            return client, parts[3]
        return client, video_path.parent.name
    except Exception:
        return "default_client", video_path.parent.name or "episode_01"


def produce_video(
    video_path: Path,
    *,
    prompt: str,
    client: str = "",
    episode: str = "",
    mode: str = "preview",
    caption_style: str = "auto",
    caption_placement: str = "auto",
    camera_style: str = "auto",
    transition_style: str = "auto",
    pacing: str = "auto",
    title: str = "",
    music_mode: str = "auto",
    clarity: float = 0.14,
    use_learned_style: bool = True,
    lock_style: bool = False,
    fetch_stock: bool = False,
    enable_broll: bool = True,
    enable_captions: bool = True,
    enable_elements: bool = True,
    enable_sfx: bool = True,
    enable_score: bool = True,
    watermark: str = "DRAFT - APPROVAL COPY",
    quiet: bool = False,
) -> dict[str, Any]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    inf_client, inf_ep = _infer_client_episode(video_path)
    client_slug = client or inf_client
    ep_name = episode or inf_ep
    proj = resolve_project(ep_name, client=client_slug, must_exist=False).ensure()

    # Load client brand profile & learned style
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

    learned = style_learner.load_learned_style(client_slug) if use_learned_style else {}
    l_prefs = (learned.get("preferences") or {}) if use_learned_style else {}

    # IMPORTANT: Do NOT let offline fallback guesses in learned_style.json lock out
    # Dynamic Auto Multi-Mix! Only lock caption/camera/transition when --lock-style
    # is explicitly passed AND Vision AI actually analyzed the reference video.
    _tx_norm = {"crisp_hard_cut": "hard_cut", "clean_cut": "hard_cut", "smooth_dissolve": "dissolve"}
    allow_style_lock = bool(lock_style and l_prefs.get("vision_used"))
    eff_cap = caption_style if caption_style != "auto" else (str(l_prefs.get("caption_style") or "auto") if allow_style_lock else "auto")
    eff_place = caption_placement if caption_placement != "auto" else (str(l_prefs.get("caption_placement") or "auto") if allow_style_lock else "auto")
    eff_cam = camera_style if camera_style != "auto" else (str(l_prefs.get("camera_style") or "auto") if allow_style_lock else "auto")
    eff_tx = transition_style if transition_style != "auto" else (_tx_norm.get(str(l_prefs.get("transition_style") or "auto").lower(), "auto") if allow_style_lock else "auto")
    eff_pacing = pacing if pacing != "auto" else str(l_prefs.get("pacing") or "auto")
    eff_clarity = float(clarity if clarity is not None else (l_prefs.get("clarity") or 0.14))
    eff_lufs = float(l_prefs.get("target_lufs") or -14.0)
    lut_name = str(l_prefs.get("lut") or "")
    lut_path = (LUTS_DIR / lut_name) if (lut_name and (LUTS_DIR / lut_name).exists()) else None

    cuts_dir = proj.merged_dir / proj.project
    prev_dir = proj.previews_dir / proj.project
    base_stem, version_num, cut_out, prev_out = versioning.allocate_edit_pair(
        video_path, cuts_dir, prev_dir, proj.deliveries_dir
    )
    scenes_dir = proj.scenes_dir / f"{base_stem}_v{version_num}_scenes"
    qa_dir = proj.analysis_dir / "qa" / f"{base_stem}_v{version_num}"
    qa_dir.mkdir(parents=True, exist_ok=True)

    def _log(msg: str) -> None:
        if not quiet:
            print(msg, flush=True)

    def _prog(pct: int, msg: str) -> None:
        if not quiet:
            print(f"[{pct:3d}%] {msg}", flush=True)

    import os
    os.environ["OVS_FETCH_STOCK"] = "1" if fetch_stock else "0"
    _log(f"=== Open Video Studio v8.0 Produce: {base_stem} v{version_num} ({client_slug}/{ep_name}) ===")
    manifest, agent_report = agent_crew.run_agentic_edit(
        video_path,
        scenes_dir,
        cut_out,
        prompt=prompt,
        pacing=eff_pacing,
        transition_style=eff_tx,
        caption_style=eff_cap,
        caption_placement=eff_place,
        camera_style=eff_cam,
        music_mode=music_mode,
        lut_path=lut_path,
        clarity=eff_clarity,
        fix_exposure=bool(l_prefs.get("fix_exposure", True)),
        target_lufs=eff_lufs,
        enable_split=True,
        enable_elements=enable_elements,
        enable_broll=enable_broll,
        enable_sfx=enable_sfx,
        enable_captions=enable_captions,
        enable_progress_bar=True,
        episode_title=title,
        accent_hex=accent_hex,
        client_dir=proj.client_dir,
        ep_raw_dir=proj.raw_dir,
        analysis_dir=proj.analysis_dir,
        business_summary=biz_summary,
        max_passes=2,
        log_cb=_log,
        progress_cb=_prog,
    )

    primary_out = cut_out
    final_out: Path | None = None
    if mode == "final":
        _, fin_ver, final_out = versioning.allocate_final_path(cut_out, proj.deliveries_dir, preferred_version=version_num)
        shutil.copy2(str(cut_out), str(final_out))
        primary_out = final_out
        _log(f"FINAL_EXPORT: {final_out}")
    elif mode == "preview":
        review_draft = SRC / "agency" / "review_draft.py"
        if review_draft.exists():
            import subprocess
            subprocess.run(
                [sys.executable, str(review_draft), "--input", str(cut_out), "--out", str(prev_out), "--text", watermark],
                check=False,
            )
            if prev_out.exists():
                primary_out = prev_out
                _log(f"PREVIEW_WM: {prev_out}")

    # Generate crisp QA contact sheet for direct Antigravity visual inspection!
    qa_sheet = qa_dir / f"{base_stem}_v{version_num}_QA_SHEET.jpg"
    vision_reviewer.build_video_contact_sheet(primary_out, qa_sheet, num_frames=6)

    score_res: dict[str, Any] = {}
    if enable_score:
        try:
            score_res = cinematography_qa.analyze_cinematography(primary_out, qa_dir)
        except Exception as exc:
            _log(f"WARN cine-score: {exc}")

    meta = {
        "version": version_num,
        "client": client_slug,
        "episode": ep_name,
        "mode": mode,
        "prompt": prompt,
        "source": str(video_path.resolve()),
        "cut_out": str(cut_out.resolve()),
        "output": str(primary_out.resolve()),
        "qa_sheet": str(qa_sheet.resolve()) if qa_sheet.exists() else "",
        "score_100": score_res.get("score_100"),
        "score_overlay": score_res.get("overlay_png", ""),
        "creative_applied": manifest.get("creative_applied") or {},
        "agent_report": agent_report,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    primary_out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.0 — Agent-First Headless Produce Engine.")
    ap.add_argument("--video", required=True, help="Path to source raw/cut video")
    ap.add_argument("--prompt", default="Clean modern video with crisp clarity and clear voice")
    ap.add_argument("--client", default="", help="Client slug (auto-inferred from clients/<slug>/...)")
    ap.add_argument("--episode", default="", help="Episode folder name (auto-inferred from path)")
    ap.add_argument("--mode", choices=["cut", "preview", "final"], default="preview")
    ap.add_argument("--caption", default="auto", help="auto or any of 15 caption styles")
    ap.add_argument("--placement", default="auto", help="auto or any of 12 spatial placements (behind_actor, curved_arc, above_head, ...)")
    ap.add_argument("--camera", default="auto", help="auto or any of 7 camera styles")
    ap.add_argument("--tx", default="auto", help="auto or any of 18 transitions")
    ap.add_argument("--pacing", default="auto")
    ap.add_argument("--title", default="", help="Optional hook/episode title")
    ap.add_argument("--music", default="auto", help="auto, none, or filename")
    ap.add_argument("--clarity", type=float, default=0.14)
    ap.add_argument("--watermark", default="DRAFT - APPROVAL COPY")
    ap.add_argument("--no-style", action="store_true", help="Ignore client learned_style.json")
    ap.add_argument("--lock-style", action="store_true", help="Lock caption/camera/transition to vision-learned style instead of Dynamic Auto Multi-Mix")
    ap.add_argument("--fetch-stock", action="store_true", help="Auto-download stock B-roll from Openverse/Wikimedia/NASA (inspect after!)")
    ap.add_argument("--no-broll", action="store_true")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-elements", action="store_true")
    ap.add_argument("--no-sfx", action="store_true")
    ap.add_argument("--no-score", action="store_true")
    ap.add_argument("--json", action="store_true", help="Print JSON summary at the end")
    args = ap.parse_args()

    res = produce_video(
        Path(args.video),
        prompt=args.prompt,
        client=args.client,
        episode=args.episode,
        mode=args.mode,
        caption_style=args.caption,
        caption_placement=args.placement,
        camera_style=args.camera,
        transition_style=args.tx,
        pacing=args.pacing,
        title=args.title,
        music_mode="none" if args.music == "none" else args.music,
        clarity=args.clarity,
        use_learned_style=not args.no_style,
        lock_style=args.lock_style,
        fetch_stock=args.fetch_stock,
        enable_broll=not args.no_broll,
        enable_captions=not args.no_captions,
        enable_elements=not args.no_elements,
        enable_sfx=not args.no_sfx,
        enable_score=not args.no_score,
        watermark=args.watermark,
        quiet=args.json,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"\nDONE v{res['version']} -> {res['output']}")
        if res.get("qa_sheet"):
            print(f"QA SHEET (inspect with read_file): {res['qa_sheet']}")
        if res.get("score_100") is not None:
            print(f"CINE SCORE: {res['score_100']}/100")


if __name__ == "__main__":
    main()
