#!/usr/bin/env python3
"""
Zero-internet synthetic smoke test for Open Video Studio.
Verifies:
  1. All Python files compile cleanly (ovs.py, src/*, tests/*)
  2. All 6 preset JSON files are valid & point to existing LUTs/scripts
  3. All 5 .cube LUT files exist and declare LUT_3D_SIZE
  4. `python ovs.py captions` generates valid HyperFrames HTML
  5. `python ovs.py edit --dry-run` plans all 8 steps cleanly
  6. FFmpeg can synthesize, grade with cool_industrial.cube, and inspect a 1s clip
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


def test_compile_all() -> None:
    targets = [ROOT / "ovs.py"] + list((ROOT / "src").rglob("*.py")) + list((ROOT / "tests").glob("*.py"))
    assert targets, "No Python files found"
    for p in targets:
        py_compile.compile(str(p), doraise=True)
    print(f"PASS compile_all ({len(targets)} files)")


def test_presets() -> None:
    presets = sorted((ROOT / "presets").glob("*.json"))
    assert len(presets) >= 6, f"Expected >=6 presets, got {len(presets)}"
    for p in presets:
        d = json.loads(p.read_text(encoding="utf-8"))
        for key in ("id", "name", "color_tokens", "editing", "audio_design", "look_and_motion"):
            assert key in d, f"{p.name} missing key '{key}'"
        lut = ROOT / d["look_and_motion"]["lut_file"]
        assert lut.exists(), f"{p.name} points to missing LUT: {lut}"
        mixer = ROOT / d["audio_design"]["mixer_script"]
        assert mixer.exists(), f"{p.name} points to missing mixer: {mixer}"
    print(f"PASS presets ({len(presets)} validated)")


def test_luts() -> None:
    luts = sorted((ROOT / "assets" / "luts").glob("*.cube"))
    assert len(luts) >= 5, f"Expected >=5 LUTs, got {len(luts)}"
    for lut in luts:
        assert "LUT_3D_SIZE" in lut.read_text(encoding="utf-8")
    print(f"PASS luts ({len(luts)} valid .cube files)")


def test_ovs_cli_and_captions() -> None:
    with tempfile.TemporaryDirectory() as td:
        tr = Path(td) / "transcript.json"
        out = Path(td) / "captions.html"
        tr.write_text(json.dumps({
            "segments": [{
                "start": 0.0, "end": 2.0, "text": "Precision builds trust every day.",
                "words": [
                    {"word": "Precision", "start": 0.1, "end": 0.5},
                    {"word": "builds", "start": 0.5, "end": 0.9},
                    {"word": "trust", "start": 0.9, "end": 1.3},
                    {"word": "every", "start": 1.3, "end": 1.6},
                    {"word": "day.", "start": 1.6, "end": 2.0},
                ],
            }]
        }), encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "ovs.py"), "captions", "--transcript", str(tr), "--out", str(out), "--keywords", "precision,trust"], check=True)
        html = out.read_text(encoding="utf-8")
        assert "data-composition-id=" in html and "window.__timelines" in html
    print("PASS ovs_captions")


def test_auto_edit_dry_run() -> None:
    r = subprocess.run([sys.executable, str(ROOT / "ovs.py"), "edit", "demo_video", "--preset", "industrial_mechanical", "--dry-run"], capture_output=True, text=True, check=True)
    assert "AUTO_EDIT_PLAN_COMPLETE" in r.stdout
    print("PASS ovs_edit --dry-run")


def test_ffmpeg_lut_render() -> None:
    ff = shutil.which("ffmpeg")
    if not ff:
        print("SKIP ffmpeg_lut_render (ffmpeg not on PATH)")
        return
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "lut_test.mp4"
        lut_esc = str(ROOT / "assets" / "luts" / "cool_industrial.cube").replace("\\", "/").replace(":", "\\:")
        subprocess.run([
            ff, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=size=320x568:rate=30:duration=1",
            "-vf", f"lut3d='{lut_esc}',noise=alls=3:allf=t+u",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out),
        ], check=True)
        assert out.exists() and out.stat().st_size > 1000
    print("PASS ffmpeg_lut_render")


def main() -> None:
    test_compile_all()
    test_presets()
    test_luts()
    test_ovs_cli_and_captions()
    test_auto_edit_dry_run()
    test_ffmpeg_lut_render()
    print("\nSMOKE_TEST_ALL_PASSED")


if __name__ == "__main__":
    main()
