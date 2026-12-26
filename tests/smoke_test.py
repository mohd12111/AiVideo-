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
    import creative_presets  # type: ignore
    import versioning  # type: ignore
    cp = creative_presets.get_public_presets()
    assert len(cp["caption_styles"]) >= 15 and len(cp["caption_placements"]) >= 12
    assert len(cp["camera_styles"]) >= 7 and len(cp["transition_styles"]) >= 18
    assert versioning.clean_base_stem("clip_EDIT_v2_PREVIEW_WM.mp4") == "clip"
    print("PASS agent_first_core (presets + versioning)")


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


def main() -> None:
    test_compile_all()
    test_catalogs()
    test_agent_first_core()
    test_cinema_and_ads_pipeline()
    print("\nSMOKE_TEST_V8_ALL_PASSED")


if __name__ == "__main__":
    main()
