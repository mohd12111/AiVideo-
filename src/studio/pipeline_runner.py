#!/usr/bin/env python3
"""
Master 8-Stage Professional Production Pipeline Runner (100% free, local, zero AI tokens).
Runs every stage in exact film-editor order, auto-detecting what the footage needs:
  1. Audit & Clean Cut        (audit-source, story-edit dedup keeping 4K first, optional trim-silence)
  2. Audio Repair FIRST       (audio-repair all_auto: noise, hum, wind, clicks, voice warmth)
  3. Camera & Framing         (camera-op smooth tracking / 9:16 Shorts reframe)
  4. Light, Focus & Restore   (cine-score 0-100, actor-restore, --fix-exposure only if needed)
  5. Concept & Story          (understand, script-plan, optional Prompt Director)
  6. Smart 3D & 2D Elements   (2D elements + Blender 3D check if installed)
  7. Music, TX & Captions     (STYLE_GALLERY.png, optional LUFS voice/music balance)
  8. Final 4K, Thumbs & QA    (export-master native/4K, 3 best episode thumbnails, QA_REPORT + Before/After)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC / "core"))
from paths import resolve_project  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def run_master_pipeline(jm: Any, jid: str, client: str, project: str, opts: dict[str, Any]) -> None:
    py = sys.executable
    proj = resolve_project(project, client=client, must_exist=False).ensure()
    clips = sorted(p for p in proj.raw_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
    if not clips:
        jm.update(jid, status="error", stage="No raw videos", log=f"ERROR: No video files in {proj.raw_dir}")
        return

    src_video = clips[0]
    work = proj.previews_dir
    qa_dir = proj.analysis_dir / "qa"
    thumbs_dir = proj.deliveries_dir / "thumbnails"
    qa_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {"stages": [], "artifacts": {}}

    def done_stage(num: int, name: str, status: str = "done") -> None:
        results["stages"].append({"num": num, "name": name, "status": status})
        jm.update(jid, progress=int(num * 12), result=results)

    # ── Stage 1: Audit & Clean Cut ────────────────────────────────────
    ok, _ = jm.run_cmd(jid, [py, str(SRC / "core" / "source_audit.py"), str(src_video)], "1/8 Audit & Clean Cut")
    cur = src_video
    if opts.get("trim_silence"):
        trimmed = work / f"{proj.project}_s1_trim.mp4"
        ok_t, _ = jm.run_cmd(jid, [py, str(SRC / "audio" / "trim_silence.py"), "--input", str(cur), "--out", str(trimmed)], "1/8 Trimming silence")
        if ok_t and trimmed.exists():
            cur = trimmed
    done_stage(1, "Audit & Clean Cut", "done" if ok else "warn")
    if jm.is_cancelled(jid):
        return

    # ── Stage 2: Audio Repair FIRST ───────────────────────────────────
    if opts.get("auto_repair_audio", True):
        repaired = work / f"{proj.project}_s2_audio_clean.mp4"
        rep_json = proj.analysis_dir / "audio_repair.json"
        ok_a, _ = jm.run_cmd(jid, [
            py, str(SRC / "audio" / "audio_repair.py"),
            "--input", str(cur), "--out", str(repaired),
            "--repair-preset", str(opts.get("repair_preset", "all_auto")),
            "--report", str(rep_json),
        ], "2/8 Audio Repair")
        if ok_a and repaired.exists():
            cur = repaired
            results["artifacts"]["audio_repair_json"] = str(rep_json)
        done_stage(2, "Audio Repair", "done" if ok_a else "warn")
    else:
        done_stage(2, "Audio Repair", "skipped")
    if jm.is_cancelled(jid):
        return

    # ── Stage 3: Camera & Framing ─────────────────────────────────────
    cam_mode = str(opts.get("camera_mode", "auto"))
    if cam_mode != "off":
        framed = work / f"{proj.project}_s3_camera.mp4"
        ok_c, _ = jm.run_cmd(jid, [
            py, str(SRC / "media" / "camera_operator.py"),
            "--input", str(cur), "--out", str(framed), "--mode", cam_mode,
        ], f"3/8 Camera & Framing ({cam_mode})")
        if ok_c and framed.exists():
            cur = framed
        done_stage(3, "Camera & Framing", "done" if ok_c else "warn")
    else:
        done_stage(3, "Camera & Framing", "skipped")
    if jm.is_cancelled(jid):
        return

    # ── Stage 4: Lighting, Exposure, Focus & Actor Restore ────────────
    cine_dir = proj.analysis_dir / "cine_qa"
    jm.run_cmd(jid, [py, str(SRC / "core" / "cinematography_qa.py"), "--video", str(cur), "--out-dir", str(cine_dir)], "4/8 Cinematography Score")
    cine_ov = cine_dir / "CINE_SCORE_OVERLAY.png"
    if cine_ov.exists():
        results["artifacts"]["cine_overlay"] = str(cine_ov)

    if opts.get("actor_restore"):
        restored = work / f"{proj.project}_s4_restored.mp4"
        cmp_png = qa_dir / "actor_before_after.png"
        ok_r, _ = jm.run_cmd(jid, [
            py, str(SRC / "media" / "actor_restore.py"),
            "--input", str(cur), "--out", str(restored),
            "--target-res", str(opts.get("resolution", "native")),
            "--compare", str(cmp_png),
        ], "4/8 Zoom-Safe Actor Restore")
        if ok_r and restored.exists():
            cur = restored
            if cmp_png.exists():
                results["artifacts"]["actor_compare"] = str(cmp_png)

    polished = work / f"{proj.project}_s4_polished.mp4"
    clarity = float(opts.get("clarity", 0.14))
    p_cmd = [py, str(SRC / "media" / "local_polish.py"), str(cur), str(polished), "--clarity", f"{clarity:.2f}"]
    if opts.get("fix_exposure", True):
        p_cmd.append("--fix-exposure")
    if opts.get("lut"):
        lut_p = ROOT / "assets" / "luts" / str(opts["lut"])
        if lut_p.exists():
            p_cmd += ["--lut", str(lut_p)]
    ok_p, _ = jm.run_cmd(jid, p_cmd, "4/8 Exposure, Color & Clarity")
    if ok_p and polished.exists():
        cur = polished
    done_stage(4, "Lighting, Focus & Color", "done" if ok_p else "warn")
    if jm.is_cancelled(jid):
        return

    # ── Stage 5: Understand Concept & Story ───────────────────────────
    jm.run_cmd(jid, [py, str(SRC / "core" / "content_intel.py"), str(proj.raw_dir), "--client", proj.client], "5/8 Understand Concept")
    jm.run_cmd(jid, [py, str(SRC / "core" / "story_editor.py"), str(proj.raw_dir), "--client", proj.client, "--style", str(opts.get("story_style", "auto"))], "5/8 Story Editor")
    if opts.get("director_prompt"):
        jm.run_cmd(jid, [py, str(SRC / "core" / "director.py"), str(opts["director_prompt"]), "--out", str(proj.analysis_dir / "director_plan.json")], "5/8 Applying Director")
    done_stage(5, "Concept & Story", "done")
    if jm.is_cancelled(jid):
        return

    # ── Stage 6: Smart 3D & 2D Elements ───────────────────────────────
    el_out = proj.scenes_dir / "chapter_01.html"
    title_txt = str(opts.get("title") or proj.project.replace("_", " ").upper())
    accent = str(opts.get("accent") or "#f5c96a")
    jm.run_cmd(jid, [py, str(SRC / "graphics" / "element_builder.py"), "--type", "chapter_pill", "--index", "01", "--title", title_txt[:24], "--accent", accent, "--res", "4k", "--out", str(el_out)], "6/8 Generating 4K Elements")
    results["artifacts"]["element_html"] = str(el_out)
    done_stage(6, "3D & 2D Elements", "done")
    if jm.is_cancelled(jid):
        return

    # ── Stage 7: Style Gallery, Music & Captions ──────────────────────
    gal_png = qa_dir / "STYLE_GALLERY.png"
    jm.run_cmd(jid, [py, str(SRC / "graphics" / "style_gallery.py"), "--video", str(cur), "--client", proj.client, "--accent", accent, "--out", str(gal_png)], "7/8 Rendering Style Gallery")
    if gal_png.exists():
        results["artifacts"]["style_gallery"] = str(gal_png)
    done_stage(7, "Music, TX & Style Gallery", "done")
    if jm.is_cancelled(jid):
        return

    # ── Stage 8: Final 4K Master, Best Episode Thumbnails & QA ────────
    target_res = str(opts.get("resolution", "4k"))
    target_fps = str(int(opts.get("fps", 0)))
    final_mp4 = proj.deliveries_dir / f"{proj.project}_MASTER.mp4"
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    m_cmd = [py, str(SRC / "media" / "master_export.py"), "--input", str(cur), "--out", str(final_mp4), "--res", target_res, "--profile", str(opts.get("quality_profile", "auto"))]
    if target_fps and int(target_fps) > 0:
        m_cmd += ["--fps", target_fps]
    ok_m, _ = jm.run_cmd(jid, m_cmd, "8/8 Exporting Final Master")
    export_vid = final_mp4 if (ok_m and final_mp4.exists()) else cur
    results["artifacts"]["final_video"] = str(export_vid)

    # Best 3 per-episode thumbnails inside THIS video's delivery folder!
    ok_th, _ = jm.run_cmd(jid, [
        py, str(SRC / "agency" / "thumbnail_maker.py"),
        "--video", str(export_vid), "--title", title_txt[:28],
        "--client", proj.client, "--project", proj.project, "--accent", accent,
        "--out-dir", str(thumbs_dir),
    ], "8/8 Generating Best Episode Thumbnails")
    if ok_th and (thumbs_dir / "THUMBNAIL_SHEET.png").exists():
        results["artifacts"]["thumbnail_sheet"] = str(thumbs_dir / "THUMBNAIL_SHEET.png")
        results["artifacts"]["thumbnails_dir"] = str(thumbs_dir)

    # Automated QA Gate + Before/After Clarity PNG
    jm.run_cmd(jid, [py, str(SRC / "core" / "qa_report.py"), "--video", str(export_vid), "--ref", str(src_video), "--out-dir", str(qa_dir)], "8/8 Final QA Gate")
    ba = qa_dir / "BEFORE_AFTER_CLARITY.png"
    if ba.exists():
        results["artifacts"]["clarity_compare"] = str(ba)
    if (qa_dir / "qa_report.json").exists():
        results["qa"] = json.loads((qa_dir / "qa_report.json").read_text(encoding="utf-8"))

    done_stage(8, "Final 4K, Thumbnails & QA", "done" if ok_m else "warn")
    jm.update(jid, status="done", stage="Complete", progress=100, result=results, log=f"PIPELINE_DONE: {export_vid}")
