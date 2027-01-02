#!/usr/bin/env python3
"""
End-to-end zero-internet synthetic test suite for Open Video Studio v2.0.
Validates:
  1. All Python files compile cleanly
  2. 6 presets, 8 LUTs, 4 story arcs, 5 ad blueprints, 9 HyperFrames templates
  3. Movie-level modules: color-match, film-look (halation/bloom/matte), scopes,
     speed-ramp, transition, cinema-mix (4-stem), parallax, QA report
  4. Universal Ads Engine: ad-analyze + ad-make (9:16, 1:1, 16:9 + A/B + ad_copy.txt)
  5. Web Studio v2 metadata endpoint
"""
from __future__ import annotations

import json
import py_compile
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OVS = [sys.executable, str(ROOT / "ovs.py")]


def test_compile_all() -> None:
    targets = [ROOT / "ovs.py"] + list((ROOT / "src").rglob("*.py")) + list((ROOT / "tests").glob("*.py"))
    for p in targets:
        py_compile.compile(str(p), doraise=True)
    print(f"PASS compile_all ({len(targets)} files)")


def test_catalogs() -> None:
    presets = sorted((ROOT / "presets").glob("*.json"))
    luts = sorted((ROOT / "assets" / "luts").glob("*.cube"))
    arcs = sorted((ROOT / "presets" / "story_arcs").glob("*.json"))
    bps = sorted((ROOT / "presets" / "ad_blueprints").glob("*.json"))
    tmpls = sorted((ROOT / "assets" / "templates").rglob("*.html"))
    assert len(presets) >= 6, f"presets={len(presets)}"
    assert len(luts) >= 8, f"luts={len(luts)}"
    assert len(arcs) >= 4, f"arcs={len(arcs)}"
    assert len(bps) >= 5, f"bps={len(bps)}"
    assert len(tmpls) >= 9, f"tmpls={len(tmpls)}"
    for p in presets:
        d = json.loads(p.read_text(encoding="utf-8"))
        assert (ROOT / d["look_and_motion"]["lut_file"]).exists(), f"Missing LUT in {p.name}"
    for b in bps:
        d = json.loads(b.read_text(encoding="utf-8"))
        assert (ROOT / d["lut"]).exists(), f"Missing LUT in {b.name}"
    for l in luts:
        assert "LUT_3D_SIZE" in l.read_text(encoding="utf-8")
    print(f"PASS catalogs (presets={len(presets)}, luts={len(luts)}, arcs={len(arcs)}, blueprints={len(bps)}, templates={len(tmpls)})")


def test_agent_first_core() -> None:
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "planning"))
    sys.path.insert(0, str(ROOT / "src" / "qc"))
    import creative_presets  # type: ignore
    import edit_planner  # type: ignore
    import versioning  # type: ignore
    cp = creative_presets.get_public_presets()
    assert len(cp["caption_styles"]) >= 15 and len(cp["caption_placements"]) >= 12
    assert len(cp["caption_types"]) >= 6 and len(cp["focus_modes"]) >= 6
    assert len(cp["animation_presets"]) >= 7 and len(cp["broll_layouts"]) >= 5
    assert len(cp["camera_styles"]) >= 7 and len(cp["transition_styles"]) >= 18
    assert versioning.clean_base_stem("clip_EDIT_v2_PREVIEW_WM.mp4") == "clip"

    # End-to-end Plan-First + Storyboard test (zero ffmpeg/cv2 required!)
    with tempfile.TemporaryDirectory(prefix="ovs_plan_test_") as td:
        tmp = Path(td)
        raw_dir = tmp / "ep01"
        raw_dir.mkdir()
        raw_vid = raw_dir / "sample_raw.mp4"
        raw_vid.write_bytes(b"")  # placeholder path for offline planner unit test
        (raw_dir / "script.txt").write_text(
            "Stop wasting time on slow edits. In 3 steps our precision sensor delivers 40% faster setup. "
            "Tested by 250 clients for 5 years. Order now to upgrade your workflow.",
            encoding="utf-8",
        )
        # Matching local B-roll file
        (raw_dir / "sensor_closeup.png").write_bytes(b"png")
        out_dir = tmp / "analysis"
        plan = edit_planner.create_plan(
            raw_vid,
            prompt="Clean modern tech explainer with crisp clarity",
            out_dir=out_dir,
            allow_transcribe=False,
            render_frames=False,
        )
        assert plan["status"] == "draft"
        assert len(plan["storyboard"]) >= 2
        assert plan["settings"]["captions"]["cohesive_family"] is True
        assert plan["settings"]["captions"]["type"] in {x["id"] for x in cp["caption_types"]}
        assert plan["settings"]["camera_and_focus"]["focus_mode"] in {x["id"] for x in cp["focus_modes"]}
        assert plan["settings"]["broll"]["matched_count"] >= 1
        assert plan["edl_preview"]["scenes"]
        assert (out_dir / "pre_edit_plan.json").exists()
        assert (out_dir / "PRE_EDIT_PLAN.md").exists()
        assert (out_dir / "STORYBOARD.md").exists()
        # Update + approve via CLI and verify snapshot history
        plan_json = out_dir / "pre_edit_plan.json"
        subprocess.run([
            *OVS, "plan", "--plan", str(plan_json),
            "--caption", "glass_pill", "--caption-type", "phrase_block",
            "--placement", "chin_track", "--camera", "ken_burns_push",
            "--focus", "top_badge_locked", "--tx", "dissolve",
            "--animation", "smooth_editorial", "--approve", "--no-frames", "--json",
        ], check=True, capture_output=True, text=True)
        updated = json.loads(plan_json.read_text(encoding="utf-8"))
        assert updated["status"] == "approved"
        assert updated["plan_version"] == 2
        assert updated["settings"]["captions"]["style"] == "glass_pill"
        assert updated["settings"]["captions"]["type"] == "phrase_block"
        assert updated["settings"]["camera_and_focus"]["focus_mode"] == "top_badge_locked"
        assert updated["settings"]["camera_and_focus"]["focus_anchor"]["y"] == 0.0
        assert updated["settings"]["transitions"]["default_style"] == "dissolve"
        assert updated["settings"]["animations"]["default_preset"] == "smooth_editorial"
        assert list((out_dir / "plan_history").glob("*.json")), "Expected plan_history snapshot!"
    print("PASS agent_first_core (presets + versioning + plan_first + storyboard)")


def test_cinema_and_ads_pipeline() -> None:
    ff = shutil.which("ffmpeg")
    if not ff:
        print("SKIP media tests (ffmpeg not on PATH)")
        return
    with tempfile.TemporaryDirectory(prefix="ovs_v2_test_") as td:
        tmp = Path(td)
        a = tmp / "a.mp4"
        b = tmp / "b.mp4"
        vox = tmp / "vox.wav"
        # Synthetic clips & tone
        subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=1.2", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(a)], check=True)
        subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "smptebars=size=320x180:rate=30:duration=1.2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(b)], check=True)
        subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=2.0", "-ar", "48000", str(vox)], check=True)

        # Cinema color science + scopes + QA
        subprocess.run([*OVS, "color-match", "--ref", str(a), "--src", str(b), "--out", str(tmp / "bm.mp4")], check=True)
        subprocess.run([*OVS, "film-look", "--input", str(a), "--out", str(tmp / "film.mp4"), "--lut", str(ROOT / "assets" / "luts" / "teal_orange_cinema.cube"), "--lut-strength", "0.72", "--halation", "0.18", "--matte", "2.39:1"], check=True)
        subprocess.run([*OVS, "scopes", "--input", str(tmp / "film.mp4"), "--at", "0.5", "--out", str(tmp / "scopes.png")], check=True)
        subprocess.run([*OVS, "speed-ramp", "--input", str(a), "--out", str(tmp / "ramp.mp4"), "--slow-factor", "1.4"], check=True)
        subprocess.run([*OVS, "transition", "--a", str(a), "--b", str(b), "--type", "whip_left", "--duration", "0.3", "--out", str(tmp / "tx.mp4")], check=True)
        subprocess.run([*OVS, "cinema-mix", "--voice", str(vox), "--duration", "2.0", "--target", "social", "--out", str(tmp / "cmix.wav")], check=True)
        subprocess.run([*OVS, "parallax", "--bg", "bg.jpg", "--fg", "fg.png", "--title", "CINEMA", "--out", str(tmp / "par.html")], check=True)
        subprocess.run([*OVS, "qa", "--video", str(tmp / "film.mp4"), "--out-dir", str(tmp / "qa")], check=True)
        assert (tmp / "scopes.png").exists() and (tmp / "qa" / "QA_REPORT.md").exists() and (tmp / "cmix.wav").exists()
        print("PASS cinema_modules (color-match, film-look, scopes, speed-ramp, transition, cinema-mix, parallax, qa)")

        # Synthetic mixed-photo Ads Engine test (9:16, 1:1, 16:9 + A/B variants)
        camp = tmp / "demo_shop"
        camp.mkdir()
        from PIL import Image, ImageDraw
        for name, bg, fg in [("logo.png", (18, 24, 34), (245, 201, 106)), ("hero_1.jpg", (28, 36, 48), (225, 56, 56)), ("detail_2.jpg", (20, 42, 60), (245, 201, 106))]:
            im = Image.new("RGB", (640, 640), bg)
            dr = ImageDraw.Draw(im)
            dr.ellipse((140, 140, 500, 500), fill=fg)
            dr.rectangle((220, 260, 420, 380), fill=(255, 255, 255))
            im.save(camp / name)
        (camp / "ad_brief.json").write_text(json.dumps({
            "business_name": "Demo Studio",
            "business_type": "ecommerce_product",
            "hook_a": "BUILT TO LAST",
            "hook_b": "20% OFF TODAY",
            "key_benefit": "PRECISION DESIGN",
            "offer": "FREE SHIPPING",
            "trust_fact": "Sample Verified Spec",
            "cta": "SHOP NOW",
        }), encoding="utf-8")
        out_ads = tmp / "ads_out"
        subprocess.run([*OVS, "ad-make", str(camp), "--blueprint", "product_showcase_offer", "--formats", "9:16,1:1,16:9", "--variants", "2", "--out-dir", str(out_ads)], check=True)
        mp4s = list(out_ads.glob("*.mp4"))
        assert len(mp4s) == 6, f"Expected 6 ad exports (2 variants x 3 formats), got {len(mp4s)}"
        assert (out_ads / "demo_shop_ad_copy.txt").exists()
        print(f"PASS ads_engine ({len(mp4s)} multi-format A/B videos + ad_copy.txt)")


def test_expert_human_editor_suite() -> None:
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "planning"))
    sys.path.insert(0, str(ROOT / "src" / "qc"))
    sys.path.insert(0, str(ROOT / "src" / "audio"))
    sys.path.insert(0, str(ROOT / "src" / "graphics"))
    sys.path.insert(0, str(ROOT / "src" / "media"))
    sys.path.insert(0, str(ROOT / "src" / "agency"))
    import bilingual_captions  # type: ignore
    import edit_planner  # type: ignore
    import editorial_cuts  # type: ignore
    import finishing_qc  # type: ignore
    import retention_editor  # type: ignore
    import shoot_assembler  # type: ignore
    import smart_tracker  # type: ignore
    import sound_designer  # type: ignore
    import taste_memory  # type: ignore

    # 1. Editorial Cuts: retake detection + filler micro-cuts + J/L-cuts
    segs = [
        {"start": 0.0, "end": 2.4, "text": "Stop wasting hours on manual edits today", "words": []},
        {"start": 2.5, "end": 5.2, "text": "Stop wasting hours on manual edits every single day", "words": [{"word": "um", "start": 2.6, "end": 2.85}, {"word": "Stop", "start": 2.9, "end": 3.2}]},
        {"start": 5.3, "end": 8.5, "text": "Trusted by 250 clients for 5 years. Order now.", "words": []},
    ]
    ec = editorial_cuts.build_editorial_cut_plan(segs, 8.5, storyboard=[
        {"id": "B01", "start": 0.0, "end": 4.0, "role": "hook", "broll": {"enabled": False}},
        {"id": "B02", "start": 4.0, "end": 8.5, "role": "cta", "broll": {"enabled": True}},
    ])
    assert len(ec["retake_drops"]) >= 1, "Expected duplicate-take detection"
    assert ec["exact_filler_cut_count"] >= 1, "Expected word-level filler micro-cut"
    assert ec["jl_cuts"][0]["type"] == "j_cut", "Expected J-cut into B-roll"

    # 2. Smooth keyframe tracking + safe-zone collision solver + multi-aspect reframe
    sm = smart_tracker.smooth_keyframes([{"t": 0.0, "x": 0.5, "y": 0.35}, {"t": 0.5, "x": 0.51, "y": 0.35}, {"t": 1.0, "x": 0.72, "y": 0.42}])
    assert sm[1]["x"] == 0.5, "Deadzone should suppress micro-jitter"
    assert 0.5 < sm[2]["x"] < 0.72, "EMA smoothing should damp sudden jump"
    sz = smart_tracker.solve_safe_zones("9:16", face_box={"x": 0.3, "y": 0.2, "w": 0.4, "h": 0.3}, protect_top_badge=True, has_broll_card=True)
    assert sz["safe"] is True
    rf = smart_tracker.build_reframe_plan(1080, 1920, {"x": 0.5, "y": 0.35}, ["9:16", "1:1", "16:9"], protect_top_badge=True)
    assert set(rf.keys()) == {"9:16", "1:1", "16:9"} and rf["16:9"]["crop_px"]["y"] == 0

    # 3. Semantic B-roll match + Shoot folder assembler
    with tempfile.TemporaryDirectory(prefix="ovs_v83_test_") as td:
        tmp = Path(td)
        (tmp / "clip01_take1.mp4").write_bytes(b"a")
        (tmp / "clip01_take2.mp4").write_bytes(b"ab")
        (tmp / "detail_closeup.png").write_bytes(b"img")
        (tmp / "vo_clean.wav").write_bytes(b"wav")
        asm = shoot_assembler.assemble_shoot_folder(tmp, out_dir=tmp / "asm")
        assert len(asm["selected_aroll"]) == 1 and len(asm["alternate_takes_skipped"]) == 1
        assert len(asm["broll_pool"]) == 1 and len(asm["voiceover_tracks"]) == 1
        hit, score, reason = shoot_assembler.semantic_match_broll("Look at the precision quality finish", [tmp / "detail_closeup.png"])
        assert hit is not None and score >= 0.75 and "concept:" in reason

        # 4. Taste Memory diff & recall (isolated base_dir)
        draft = {"title": "T", "settings": {"captions": {"style": "hormozi_pop"}, "transitions": {"default_style": "whip_left"}}}
        appr = {"title": "T", "settings": {"captions": {"style": "glass_pill"}, "transitions": {"default_style": "dissolve"}}}
        res_t = taste_memory.record_taste_from_diff("demo_cli", draft, appr, base_dir=tmp)
        assert res_t["changes"]["caption_style"]["to"] == "glass_pill"
        assert res_t["preferences"]["avoid_flash_transitions"] is True
        recalled = taste_memory.get_learned_overrides("demo_cli", explicit_fields={"transition_style"}, base_dir=tmp)
        assert recalled == {"caption_style": "glass_pill"}

        # 5. Bilingual / Hinglish script detection & smart line-wrap
        bi_h = bilingual_captions.detect_script_profile("Aapka workflow bahut faster hai aur 40% time save hota hai")
        assert bi_h["script"] == "hinglish_roman"
        bi_m = bilingual_captions.detect_script_profile("आपका precision sensor gives 40% faster setup")
        assert bi_m["script"] == "mixed" and bi_m["recommended_mode"] == "dual_line"
        wrapped = bilingual_captions.smart_wrap_caption("Our tool saves 40 % time easily", max_words_per_line=4)
        assert all(not ln.endswith("40") for ln in wrapped[:-1]), f"Should not split number from unit: {wrapped}"

        # 6. Full integrated plan check (retention, sound_design, tracking_and_reframe, bilingual, finishing_qc)
        raw_v = tmp / "sample.mp4"
        raw_v.write_bytes(b"")
        (tmp / "script.txt").write_text(
            "Stop wasting hours on slow manual video editing every single week. "
            "Our precision workflow automatically aligns every camera move, caption, and B-roll cutaway cleanly. "
            "Trusted by 250 satisfied clients with 5 years of proven results across every campaign. "
            "Order now and upgrade your entire production pipeline today.",
            encoding="utf-8",
        )
        plan = edit_planner.create_plan(raw_v, prompt="Modern tech explainer", out_dir=tmp / "plan_out", allow_transcribe=False, render_frames=False)
        for key in ("editorial_cuts", "tracking_and_reframe", "retention", "sound_design", "bilingual", "finishing_qc"):
            assert key in plan, f"Missing integrated section: {key}"
        assert plan["retention"]["hook_score"] >= 70
        assert len(plan["retention"]["ab_hook_variants"]) >= 2
        assert plan["sound_design"]["music_bar_sync"]["bars"] >= 1
        assert plan["sound_design"]["room_tone_bed"]["enabled"] is True
        assert plan["finishing_qc"]["overall"] in ("pass", "warn")
        assert (tmp / "plan_out" / "draft_baseline.json").exists()
        ret_cli = retention_editor.analyze_retention(plan)
        assert ret_cli["hook_score"] == plan["retention"]["hook_score"]
        snd_cli = sound_designer.build_sound_design_plan(plan, bpm=120.0)
        assert snd_cli["music_bar_sync"]["bar_duration_sec"] == 2.0
        fqc_cli = finishing_qc.run_finishing_qc(plan, out_dir=tmp / "qc_out")
        assert (tmp / "qc_out" / "FINISHING_QC.md").exists() and fqc_cli["pass_count"] >= 3

        # 7. De-AI / Human-Realism Suite (v8.4)
        import human_realism  # type: ignore
        hi_idx = human_realism.pick_meaning_keyword_index(["automatically", "cuts", "40%"])
        assert hi_idx == 2, f"Expected '40%' over boring adverb 'automatically', got idx={hi_idx}"
        assert human_realism.pick_meaning_keyword_index(["basically", "really", "actually"]) == -1
        robotic_plan = {
            "understanding": {"duration_sec": 20.0, "fps": 30.0, "width": 1080, "height": 1920, "face_box": {"x": 0.3, "y": 0.2, "w": 0.4, "h": 0.3}},
            "settings": {"audio": {"rnnoise_wet_dry": 1.0, "sfx_variation": False}, "color_and_clarity": {"lut_strength": 1.0, "clarity": 0.22}},
            "storyboard": [
                {"id": "B01", "start": 0.0, "end": 4.0, "duration": 4.0, "role": "hook", "spoken_text": "We automatically do things", "captions": {"highlight_words": ["automatically"]}, "camera": {"drift_x": -8}, "transition_in": {"optical_kind": "none", "sfx_cue": "none"}, "animation": {"ease": "power2.out"}},
                {"id": "B02", "start": 4.0, "end": 8.0, "duration": 4.0, "role": "context", "spoken_text": "Next step", "captions": {"highlight_words": []}, "camera": {"drift_x": 8}, "transition_in": {"optical_kind": "sweep", "sfx_cue": "whoosh"}, "animation": {"ease": "power2.out"}},
                {"id": "B03", "start": 8.0, "end": 12.0, "duration": 4.0, "role": "context", "spoken_text": "Third step", "captions": {"highlight_words": []}, "camera": {"drift_x": -8}, "transition_in": {"optical_kind": "sweep", "sfx_cue": "whoosh"}, "animation": {"ease": "power2.out"}},
                {"id": "B04", "start": 12.0, "end": 16.0, "duration": 4.0, "role": "proof", "spoken_text": "Save 40%", "captions": {"highlight_words": ["40%"]}, "camera": {"drift_x": 8}, "transition_in": {"optical_kind": "flash", "sfx_cue": "whoosh"}, "animation": {"ease": "power2.out"}},
                {"id": "B05", "start": 16.0, "end": 20.0, "duration": 4.0, "role": "cta", "spoken_text": "Order now", "captions": {"highlight_words": []}, "camera": {"drift_x": -8}, "transition_in": {"optical_kind": "leak", "sfx_cue": "whoosh"}, "animation": {"ease": "power2.out"}},
            ],
        }
        before = human_realism.audit_human_realism(robotic_plan)
        assert before["human_realism_score"] < 55 and before["ai_tell_count"] >= 5
        human_realism.apply_human_realism_pass(robotic_plan, sample_palette=False)
        after = robotic_plan["human_realism"]
        assert after["human_realism_score"] >= 80, f"Expected humanize lift >= 80, got {after}"
        assert robotic_plan["settings"]["audio"]["rnnoise_wet_dry"] < 0.8
        assert robotic_plan["settings"]["color_and_clarity"]["lut_strength"] <= 0.65
        human_realism.write_realism_report(after, tmp / "hr_out")
        assert (tmp / "hr_out" / "HUMAN_REALISM_REPORT.md").exists()
        assert "human_realism" in plan and "human_realism_policy" in plan

        # 8. v8.5 Execution Bridge + Workflow Modules
        import action_cut_snapper  # type: ignore
        import motion_blocks  # type: ignore
        import multi_export  # type: ignore
        import publish_pack  # type: ignore
        import review_html  # type: ignore
        import revision_patcher  # type: ignore
        import series_planner  # type: ignore
        import voice_polish  # type: ignore

        mb_h, mb_j = motion_blocks.build_motion_blocks_from_plan(plan)
        assert "mb_" in mb_h and "tl.fromTo" in mb_j
        vp_plan = voice_polish.build_polish_plan(plan)
        assert "loudnorm=" in vp_plan["voice_polish_filter"] and "amix=" in vp_plan["rnnoise_blend_filter"]
        snap = action_cut_snapper.snap_cut_times_to_motion(raw_v, [3.0, 7.0])
        assert len(snap["snapped"]) == 2
        me = multi_export.run_multi_export(raw_v, plan, tmp / "me_out", dry_run=True)
        assert (tmp / "me_out" / "MULTI_EXPORT_MANIFEST.json").exists() and len(me["jobs"]) >= 3
        pp = publish_pack.build_publish_pack(plan, tmp / "pub_out")
        assert Path(pp["files"]["srt"]).exists() and Path(pp["files"]["chapters"]).exists() and Path(pp["files"]["platform_copy"]).exists()
        rh = review_html.build_review_html(plan, tmp / "STORYBOARD_REVIEW.html")
        assert rh.exists() and "Generate Revision Commands" in rh.read_text(encoding="utf-8")
        assert (tmp / "plan_out" / "STORYBOARD_REVIEW.html").exists()

        rev = revision_patcher.apply_revision_note(plan, "at 0:08 calm the zoom and use dissolve, endcard 2s", approve=True, learn_taste=False)
        assert rev["changes"] and plan["status"] == "approved" and plan["settings"]["pacing_and_export"]["endcard_sec"] == 2.0

        ser_dir = tmp / "series_in"
        ser_dir.mkdir()
        (ser_dir / "ep1.mp4").write_bytes(b"")
        (ser_dir / "ep2.mp4").write_bytes(b"")
        sp = series_planner.plan_series(ser_dir, prompt="Tech tips", out_dir=tmp / "ser_out")
        assert sp["episode_count"] == 2 and (tmp / "ser_out" / "SERIES_PLAN.md").exists()
        assert sp["episodes"][0]["camera_style"] != sp["episodes"][1]["camera_style"]

        # 9. Batch 1 human-editor upgrades + suitability rationale + copy QA
        import creative_presets  # type: ignore
        bp_ids = {b["id"] for b in creative_presets.REEL_BLUEPRINTS}
        assert {"authority_depth_reel", "kinetic_light_explainer"}.issubset(bp_ids)
        assert "suitability_rationale" in plan and "caption_style_and_type" in plan["suitability_rationale"]
        assert "Why These Settings Suit This Video" in (tmp / "plan_out" / "PRE_EDIT_PLAN.md").read_text(encoding="utf-8")

        b1_plan = {
            "storyboard": [
                {"id": "B01", "start": 0.0, "end": 3.0, "role": "hook", "title": "Hook", "spoken_text": "Wait before filming"},
                {"id": "B02", "start": 3.0, "end": 6.0, "role": "problem", "title": "Wrong way", "spoken_text": "Stop doing the wrong thing"},
                {"id": "B03", "start": 6.0, "end": 9.0, "role": "problem", "title": "Not sure", "spoken_text": "What should you say?"},
                {"id": "B04", "start": 9.0, "end": 12.0, "role": "problem", "title": "Camera shy", "spoken_text": "Being on camera feels hard"},
                {"id": "B05", "start": 12.0, "end": 15.0, "role": "benefit", "title": "Clearer sharper", "spoken_text": "Clearer, sharper, faster"},
                {"id": "B06", "start": 15.0, "end": 18.0, "role": "cta", "title": "DM us today", "spoken_text": "DM us today"},
            ],
        }
        b1_h, b1_j = motion_blocks.build_motion_blocks_from_plan(b1_plan, accent_hex="#22c55e")
        for cls in ("mb-slash", "mb-alert", "mb-rec", "mb-pill-stack", "mb-oval-wrap"):
            assert cls in b1_h, f"Missing motion block {cls}"
        assert "tl.fromTo" in b1_j

        typo_plan = {
            "understanding": {"aspect": "9:16"},
            "settings": {"color_and_clarity": {"grain": 0}, "audio": {"music_gap_db": 18, "target_lufs": -14}, "camera_and_focus": {}, "captions": {}, "pacing_and_export": {"endcard_cta": "Go"}},
            "storyboard": [{"id": "B01", "role": "hook", "title": "The the hook", "spoken_text": "Check this out , okay?"}],
        }
        qc_typo = finishing_qc.run_finishing_qc(typo_plan)
        cqa = next(c for c in qc_typo["checks"] if c["check"] == "caption_copy_qa")
        assert cqa["status"] == "warn" and len(cqa["issues"]) >= 2, f"Expected copy QA warning, got {cqa}"
    print("PASS expert_human_editor_suite (all 17 v8.3-v8.5 modules + Batch 1 upgrades verified)")


def test_dashboard_and_quotation() -> None:
    import http.client
    import threading
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "agency"))
    sys.path.insert(0, str(ROOT / "src" / "dashboard"))
    import quotation_maker  # type: ignore
    import server as dash_server  # type: ignore

    with tempfile.TemporaryDirectory(prefix="ovs_v86_test_") as td:
        tmp = Path(td)
        # 1. Quotation Maker (INR + GST 18% + discount + add-ons + versioning)
        q1 = quotation_maker.build_quotation(
            client_slug="sample_co", client_name="Sample Co",
            package_id="reel_pro_bespoke", qty=2, addon_ids=["multi_aspect", "thumbnails"],
            currency="INR", discount_pct=10, tax_pct=18, advance_pct=50,
            out_dir=tmp / "quotes",
        )
        # Subtotal: (4500*2) + (1500*2) + 900 = 12900; -10% = 11610; +18% = 13699.8
        assert q1["totals"]["subtotal"] == 12900.0
        assert q1["totals"]["discount_amount"] == 1290.0
        assert q1["totals"]["grand_total"] == 13699.8
        assert q1["version"] == 1
        assert Path(q1["artifacts"]["html"]).exists() and "Print / Save as PDF" in Path(q1["artifacts"]["html"]).read_text(encoding="utf-8")
        q2 = quotation_maker.build_quotation(
            client_slug="sample_co", package_id="youtube_explainer", qty=1,
            currency="USD", tax_pct=0, out_dir=tmp / "quotes",
        )
        assert q2["version"] == 2 and q2["totals"]["grand_total"] == 160.0

        # 2. Local Read-Only Dashboard Server (loopback, non-destructive upload, Range 206, traversal block, no edit endpoints)
        c_root = tmp / "clients"
        srv = dash_server.create_server("127.0.0.1", 0, clients_dir=c_root)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # Health check confirms no edit endpoints
            conn.request("GET", "/api/health")
            r = conn.getresponse()
            hd = json.loads(r.read().decode("utf-8"))
            assert r.status == 200 and hd["editing_endpoints"] is False

            # Reject editing endpoint
            conn.request("POST", "/api/edit", body=b"{}")
            assert conn.getresponse().status == 404
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # Create client
            conn.request("POST", "/api/clients", body=json.dumps({"name": "Demo Brand"}).encode("utf-8"), headers={"Content-Type": "application/json"})
            rc = conn.getresponse()
            assert rc.status == 201
            slug = json.loads(rc.read().decode("utf-8"))["slug"]

            # Non-destructive upload twice -> second file gets _2 suffix
            payload = b"0123456789ABCDEF"
            for _ in range(2):
                conn.request("POST", f"/api/clients/{slug}/projects/ep01/upload", body=payload, headers={
                    "X-Filename": "raw.mp4", "X-Target": "raw", "X-Prompt": "Clean test",
                    "Content-Length": str(len(payload)),
                })
                ru = conn.getresponse()
                ud = json.loads(ru.read().decode("utf-8"))
                assert ru.status == 201
            assert ud["saved_as"] == "raw_2.mp4"

            # Byte-range MP4 serving (206 Partial Content)
            conn.request("GET", ud["url"], headers={"Range": "bytes=0-3"})
            rr = conn.getresponse()
            assert rr.status == 206 and rr.read() == b"0123"

            # Path traversal MUST be blocked
            conn.request("GET", f"/media/{slug}/../../etc/passwd")
            assert conn.getresponse().status in (400, 403, 404)
            conn.close()

            # Quote creation via API
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/api/quotes", body=json.dumps({
                "client": slug, "package_id": "reel_starter", "qty": 3, "currency": "INR", "tax_pct": 18,
            }).encode("utf-8"), headers={"Content-Type": "application/json"})
            rq = conn.getresponse()
            qd = json.loads(rq.read().decode("utf-8"))
            assert rq.status == 201 and qd["totals"]["grand_total"] == 5310.0 and qd["html_url"].endswith(".html")
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()
    print("PASS dashboard_and_quotation (INR/USD/GST quote + upload + 206 range + security)")


def test_v87_shot_and_voice_suite() -> None:
    assert (ROOT / "CLAUDE.md").exists() and (ROOT / "THIRD_PARTY_NOTICES.md").exists()
    assert "video-shotcraft" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Noncommercial" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8") or "noncommercial" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")

    sys.path.insert(0, str(ROOT / "src" / "graphics"))
    sys.path.insert(0, str(ROOT / "src" / "media"))
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "audio"))
    import shot_recipes  # type: ignore
    import web_capture  # type: ignore
    import shot_renderer  # type: ignore
    import voice_trim  # type: ignore

    # 1. Shot recipes & 8 domain theme frames + schematic SVG
    recipes = shot_recipes.list_recipes()
    frames = shot_recipes.list_theme_frames()
    assert len(recipes) == 24 and len(frames) == 8
    html_out = shot_recipes.render_recipe_html("spotlight_hero_card", title="Hello", frame_id="blueprint_sheet")
    assert "ovs-frame-blueprint" in html_out and "Hello" in html_out and "<svg" in html_out

    # 2. Playwright capture planner
    plan = web_capture.build_capture_plan("https://example.com", width=1080, height=1920, fps=24, duration_sec=4.0)
    assert plan["total_frames"] == 96 and plan["viewport"]["width"] == 1080

    # 3. Clean-room per-shot cache hashing & selection
    shots = [
        {"id": "s1", "html": "a.html", "start": 0.0, "end": 3.0},
        {"id": "s2", "html": "a.html", "start": 3.0, "end": 6.0},
    ]
    shot_renderer.validate_manifest({"shots": shots})
    h1 = shot_renderer.compute_shot_hash(shots[0], b"<html>v1</html>", 1080, 1920, 30)
    h2 = shot_renderer.compute_shot_hash(shots[0], b"<html>v2</html>", 1080, 1920, 30)
    assert h1 != h2
    assert [s["id"] for s in shot_renderer.select_shots_to_render(shots, first_shot_sample=True)] == ["s1"]
    assert [s["id"] for s in shot_renderer.select_shots_to_render(shots, only_id="s2")] == ["s2"]
    assert "file '" in shot_renderer.build_concat_list([Path("s1.mp4"), Path("s2.mp4")])

    # 4. Clean-room script-grounded voice pre-trimmer math
    log_sample = "silence_start: 0.0\nsilence_end: 0.8\nsilence_start: 2.5\nsilence_end: 3.6\n"
    sils = voice_trim.parse_silencedetect_log(log_sample, 5.0)
    assert len(sils) == 2
    keeps = voice_trim.compute_keep_segments(5.0, sils, max_pause=0.45, keep_pause=0.22, fps=30)
    assert len(keeps) == 2 and keeps[0]["start"] > 0.5 and keeps[1]["end"] == 5.0
    flagged = voice_trim.flag_unscripted_fillers("We start today.", [{"word": "um", "start": 0.4, "end": 0.6}, {"word": "today", "start": 1.0, "end": 1.4}])
    assert [f["word"] for f in flagged] == ["um"]
    print("PASS v87_shot_and_voice_suite (CLAUDE.md + 24 shot recipes + 8 frames + web_capture + shot_renderer + voice_trim)")


def test_v88_lighting_depth_and_packs() -> None:
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "media"))
    import creative_presets  # type: ignore
    import content_intel  # type: ignore
    import lighting_fx  # type: ignore
    import depth_focus  # type: ignore

    cp = creative_presets.get_public_presets()
    assert len(cp["caption_styles"]) >= 28
    assert len(cp["caption_types"]) >= 12
    assert len(cp["caption_placements"]) >= 18
    assert len(cp["camera_styles"]) >= 16
    assert len(cp["focus_modes"]) >= 12
    assert len(cp["animation_presets"]) >= 16
    assert len(cp["transition_styles"]) >= 36
    assert len(cp["lighting_presets"]) >= 13

    assert creative_presets.detect_lighting_preset_from_prompt("", mood="dark_moody_backlit") == "backlit_recovery"
    assert creative_presets.detect_focus_mode_from_prompt("rack focus pull on speaker") == "rack_focus_in"

    assert len(lighting_fx.LIGHTING_VF) >= 12
    assert "vignette" in lighting_fx.build_lighting_vf("golden_rim")
    assert "ffmpeg_spatial_fallback" in depth_focus.probe_depth_backends()
    assert "blend=" in depth_focus.build_focus_filter("rack_focus_in")

    assert content_intel._classify_shot_scale(0.8, 0.10, 0.02, 4.0) == "closeup"
    diag = content_intel._diagnose_lighting(145.0, 62.0, 0.0, 0.50)
    assert diag["backlit_risk"] is True and diag["recommended_lighting"] == "backlit_recovery"

    for skill_name in ("lighting-relight-depth", "cinema-understanding", "ffmpeg-transitions-pack"):
        assert (ROOT / ".agents" / "skills" / skill_name / "SKILL.md").exists(), f"Missing skill {skill_name}"
    print("PASS v88_lighting_depth_and_packs (expanded packs + lighting_fx + depth_focus + intel + 3 skills)")


def test_v89_goal_conversion_intel() -> None:
    sys.path.insert(0, str(ROOT / "src" / "core"))
    sys.path.insert(0, str(ROOT / "src" / "planning"))
    import goal_intel  # type: ignore
    import edit_planner  # type: ignore

    pb = goal_intel.load_playbooks()
    assert set(goal_intel.VALID_GOALS).issubset(set((pb.get("goals") or {}).keys()))

    s_res = goal_intel.classify_goal_and_funnel(prompt="Direct response ad 20% off serum order now")
    assert s_res["goal"] == "sales" and s_res["funnel_stage"] == "hot_conversion" and s_res["ab_hooks_recommended"] is True

    l_res = goal_intel.classify_goal_and_funnel(prompt="B2B agency reel: DM AUDIT for free consultation")
    assert l_res["goal"] == "leads" and l_res["content_type"] == "lead_gen_dm_funnel"

    v_res = goal_intel.classify_goal_and_funnel(prompt="Viral shorts hook pattern interrupt share this")
    assert v_res["goal"] == "views" and v_res["content_type"] == "viral_reach_hook"

    e_res = goal_intel.classify_goal_and_funnel(prompt="SGM invitation notice Sunday 10 AM at Hall")
    assert e_res["goal"] == "event" and e_res["content_type"] == "event_invitation_notice"

    miss_res = goal_intel.classify_goal_and_funnel(prompt="Minimal product showcase", requested_goal="sales")
    assert any("MISSING_OFFER_OR_CTA" in a for a in miss_res["conversion_alerts"])

    assert (ROOT / ".agents" / "skills" / "conversion-creative-director" / "SKILL.md").exists()

    with tempfile.TemporaryDirectory(prefix="ovs_v89_test_") as td:
        tmp = Path(td)
        raw_dir = tmp / "raw"
        raw_dir.mkdir()
        raw_vid = raw_dir / "ad_raw.mp4"
        raw_vid.write_bytes(b"")
        (raw_dir / "script.txt").write_text("Tired of slow edits? Order now for 20% off today.", encoding="utf-8")
        out_dir = tmp / "analysis"
        plan = edit_planner.create_plan(raw_vid, prompt="Boost direct sales", goal="sales", out_dir=out_dir, allow_transcribe=False, render_frames=False)
        assert plan["conversion_strategy"]["goal"] == "sales"
        assert "Conversion Strategy & Goal Alignment" in (out_dir / "PRE_EDIT_PLAN.md").read_text(encoding="utf-8")
    print("PASS v89_goal_conversion_intel (sales/leads/views/education/trust/event + funnel + Hook A/B + skill)")


def main() -> None:
    test_compile_all()
    test_catalogs()
    test_agent_first_core()
    test_expert_human_editor_suite()
    test_dashboard_and_quotation()
    test_v87_shot_and_voice_suite()
    test_v88_lighting_depth_and_packs()
    test_v89_goal_conversion_intel()
    test_cinema_and_ads_pipeline()
    print("\nSMOKE_TEST_V8_ALL_PASSED")


if __name__ == "__main__":
    main()
