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
sys.path.insert(0, str(SRC / "planning"))
sys.path.insert(0, str(SRC / "qc"))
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
    plan_path: Path | None = None,
    plan_first: bool = False,
    quiet: bool = False,
) -> dict[str, Any]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    inf_client, inf_ep = _infer_client_episode(video_path)
    client_slug = client or inf_client
    ep_name = episode or inf_ep
    proj = resolve_project(ep_name, client=client_slug, must_exist=False).ensure()

    def _log(msg: str) -> None:
        if not quiet:
            print(msg, flush=True)

    # Plan-First gate: generate editable pre_edit_plan.json + visual STORYBOARD and stop before rendering!
    if plan_first:
        import edit_planner
        plan = edit_planner.create_plan(
            video_path,
            prompt=prompt,
            client=client_slug,
            episode=ep_name,
            title=title,
            engine="produce",
            caption_style=caption_style,
            caption_placement=caption_placement,
            camera_style=camera_style,
            transition_style=transition_style,
            pacing=pacing,
            music_mode=music_mode,
            clarity=clarity,
        )
        if not quiet:
            edit_planner.print_plan_summary(plan)
        return {
            "mode": "plan_first",
            "status": plan["status"],
            "plan_version": plan["plan_version"],
            "plan_json": plan["artifacts"].get("plan_json", ""),
            "plan_md": plan["artifacts"].get("plan_md", ""),
            "storyboard_md": plan["artifacts"].get("storyboard_md", ""),
            "storyboard_sheet": plan["artifacts"].get("storyboard_sheet", ""),
            "output": plan["artifacts"].get("plan_md", ""),
            "version": plan["plan_version"],
        }

    # Load explicit or auto-discovered pre_edit_plan.json (consumes storyboard EDL + settings!)
    active_plan: dict[str, Any] = {}
    active_plan_file = ""
    cand_plan = Path(plan_path) if plan_path else (proj.analysis_dir / "pre_edit_plan.json")
    if cand_plan.exists():
        try:
            loaded = json.loads(cand_plan.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict) and loaded.get("storyboard"):
                if plan_path is not None or loaded.get("status") == "approved":
                    active_plan = loaded
                    active_plan_file = str(cand_plan.resolve())
                    _log(f"LOADED_PLAN: {cand_plan.name} (status={active_plan.get('status', 'draft')}, v{active_plan.get('plan_version', 1)})")
        except Exception:
            active_plan = {}
    p_set = active_plan.get("settings") or {}
    p_cap = p_set.get("captions") or {}
    p_cam = p_set.get("camera_and_focus") or {}
    p_tx = p_set.get("transitions") or {}
    p_br = p_set.get("broll") or {}
    p_col = p_set.get("color_and_clarity") or {}
    p_aud = p_set.get("audio") or {}
    p_exp = p_set.get("pacing_and_export") or {}
    if active_plan:
        if caption_style == "auto" and p_cap.get("style"):
            caption_style = str(p_cap["style"])
        if caption_placement == "auto" and p_cap.get("placement"):
            caption_placement = str(p_cap["placement"])
        if camera_style == "auto" and p_cam.get("default_style"):
            camera_style = str(p_cam["default_style"])
        if transition_style == "auto" and p_tx.get("default_style"):
            transition_style = str(p_tx["default_style"])
        if pacing == "auto" and p_exp.get("pacing"):
            pacing = str(p_exp["pacing"])
        if not title and active_plan.get("title"):
            title = str(active_plan["title"])
        if music_mode == "auto" and p_aud.get("music_mode"):
            music_mode = str(p_aud["music_mode"])
        if enable_broll and "enabled" in p_br:
            enable_broll = bool(p_br["enabled"])
        if enable_captions and "enabled" in p_cap:
            enable_captions = bool(p_cap["enabled"])
        if enable_sfx and "sfx_enabled" in p_aud:
            enable_sfx = bool(p_aud["sfx_enabled"])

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
    eff_clarity = float(p_col.get("clarity") if (active_plan and clarity == 0.14 and "clarity" in p_col) else (clarity if clarity is not None else (l_prefs.get("clarity") or 0.14)))
    eff_lufs = float(p_aud.get("target_lufs") or l_prefs.get("target_lufs") or -14.0)
    lut_name = str(p_col.get("lut") or l_prefs.get("lut") or "")
    lut_path = (LUTS_DIR / lut_name) if (lut_name and (LUTS_DIR / lut_name).exists()) else None

    cuts_dir = proj.merged_dir / proj.project
    prev_dir = proj.previews_dir / proj.project
    base_stem, version_num, cut_out, prev_out = versioning.allocate_edit_pair(
        video_path, cuts_dir, prev_dir, proj.deliveries_dir
    )
    scenes_dir = proj.scenes_dir / f"{base_stem}_v{version_num}_scenes"
    qa_dir = proj.analysis_dir / "qa" / f"{base_stem}_v{version_num}"
    qa_dir.mkdir(parents=True, exist_ok=True)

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
        fix_exposure=bool(p_col.get("auto_exposure", l_prefs.get("fix_exposure", True))),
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
        custom_edl=active_plan.get("edl_preview") if active_plan else None,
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
        "plan_json": active_plan_file,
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
    ap.add_argument("--plan", default="", help="Optional pre_edit_plan.json from `ovs.py plan`")
    ap.add_argument("--plan-first", action="store_true", help="Analyze video, generate plan + storyboard, and stop before rendering")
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
        plan_path=Path(args.plan) if args.plan else None,
        plan_first=args.plan_first,
        quiet=args.json,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    elif res.get("mode") == "plan_first":
        print(f"\nPLAN_FIRST_READY -> {res['plan_md']}")
        print(f"STORYBOARD       -> {res['storyboard_md']}")
    else:
        print(f"\nDONE v{res['version']} -> {res['output']}")
        if res.get("qa_sheet"):
            print(f"QA SHEET (inspect with read_file): {res['qa_sheet']}")
        if res.get("score_100") is not None:
            print(f"CINE SCORE: {res['score_100']}/100")


if __name__ == "__main__":
    main()
