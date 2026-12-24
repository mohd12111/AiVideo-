#!/usr/bin/env python3
"""
Open Video Studio — Doctor & Hardware Auto-Profiler
Checks CLIs, FFmpeg filters, Python libraries, GPU/CUDA/Vulkan, disk space,
and downloaded CC0 models. Writes profile.local.json so defaults match the PC.

Usage:
  python scripts/doctor.py
  python scripts/doctor.py --json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / "profile.local.json"


def _have_cmd(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        candidates = {
            "blender": [r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"],
            "inkscape": [r"C:\Program Files\Inkscape\bin\inkscape.exe"],
            "kdenlive": [
                str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Kdenlive" / "bin" / "kdenlive.exe"),
                r"C:\Program Files\Kdenlive\bin\kdenlive.exe",
            ],
            "audacity": [
                r"C:\Program Files\Audacity 4\bin\Audacity4.exe",
                r"C:\Program Files\Audacity\Audacity.exe",
            ],
        }
        for p in candidates.get(name, []):
            if Path(p).exists():
                return p
    return None


def _check_ffmpeg_filters() -> dict[str, bool]:
    req = ["arnndn", "lut3d", "loudnorm", "cas", "vignette", "sidechaincompress", "vidstabtransform"]
    ff = _have_cmd("ffmpeg")
    if not ff:
        return {k: False for k in req}
    try:
        out = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=15).stdout
        return {k: (f" {k} " in out) for k in req}
    except Exception:
        return {k: False for k in req}


def _detect_gpu() -> dict[str, object]:
    gpu_name = "Unknown / CPU"
    has_nvidia = shutil.which("nvidia-smi") is not None
    if has_nvidia:
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=8)
            if r.returncode == 0 and r.stdout.strip():
                gpu_name = r.stdout.strip().splitlines()[0]
        except Exception:
            pass
    elif os.name == "nt":
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)"],
                capture_output=True, text=True, timeout=10,
            )
            if r.stdout.strip():
                gpu_name = r.stdout.strip()
        except Exception:
            pass
    tier = "pro_gpu" if has_nvidia else "balanced_cpu"
    hw_encoders: list[str] = []
    if _have_cmd("ffmpeg"):
        for enc in ["h264_nvenc", "hevc_nvenc", "av1_nvenc", "h264_qsv", "hevc_qsv", "h264_amf", "hevc_amf", "h264_videotoolbox", "hevc_videotoolbox"]:
            try:
                rc = subprocess.run(
                    ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=0.2", "-c:v", enc, "-f", "null", "-"],
                    capture_output=True, timeout=8,
                ).returncode
                if rc == 0:
                    hw_encoders.append(enc)
            except Exception:
                pass
    best_enc = hw_encoders[0] if hw_encoders else "libx264"
    return {
        "name": gpu_name,
        "has_nvidia_cuda": has_nvidia,
        "working_hw_encoders": hw_encoders,
        "profile": tier,
        "whisper_model": "medium" if has_nvidia else "small",
        "ffmpeg_encoder": best_enc,
        "blender_samples": 48 if has_nvidia else 14,
    }


def _check_python_pkgs() -> dict[str, bool]:
    pkgs = ["numpy", "PIL", "cv2", "scipy", "scenedetect", "faster_whisper", "rembg", "onnxruntime", "librosa", "soundfile", "pysubs2", "rich", "jsonschema"]
    out = {}
    for p in pkgs:
        try:
            __import__(p)
            out[p] = True
        except Exception:
            out[p] = False
    return out


def _check_models() -> dict[str, bool]:
    def _pick(rel_a: str, rel_b: str) -> Path:
        pa = ROOT / "assets" / rel_a
        return pa if pa.exists() else (ROOT / "04_assets_and_elements" / rel_b)

    files = {
        "rnnoise_sh.rnnn": _pick("models/sh.rnnn", "models/sh.rnnn"),
        "yunet_face.onnx": _pick("models/face_detection_yunet_2023mar.onnx", "models/face_detection_yunet_2023mar.onnx"),
        "hdri_studio_small_09": _pick("hdri/studio_small_09_2k.hdr", "hdri/studio_small_09_2k.hdr"),
        "hdri_photo_studio_loft": _pick("hdri/photo_studio_loft_hall_2k.hdr", "hdri/photo_studio_loft_hall_2k.hdr"),
    }
    return {k: (p.exists() and p.stat().st_size > 10_000) for k, p in files.items()}


def run_report(write_profile: bool = True) -> dict[str, object]:
    cli_names = ["ffmpeg", "ffprobe", "node", "npm", "hyperframes", "blender", "magick", "inkscape", "yt-dlp", "auto-editor", "scenedetect", "kdenlive", "audacity"]
    clis = {c: (_have_cmd(c) or "") for c in cli_names}
    filters = _check_ffmpeg_filters()
    pkgs = _check_python_pkgs()
    models = _check_models()
    gpu = _detect_gpu()
    free_gb = round(shutil.disk_usage(ROOT).free / (1024 ** 3), 1)
    presets = sorted([p.stem for p in (ROOT / "presets").glob("*.json")]) if (ROOT / "presets").exists() else []
    luts = sorted([p.name for p in (ROOT / "assets" / "luts").glob("*.cube")]) if (ROOT / "assets" / "luts").exists() else []

    report = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "repo_root": str(ROOT),
        "disk_free_gb": free_gb,
        "gpu": gpu,
        "cli_tools": clis,
        "ffmpeg_filters": filters,
        "python_packages": pkgs,
        "cc0_models_and_hdri": models,
        "presets": presets,
        "luts": luts,
    }
    if write_profile:
        PROFILE_PATH.write_text(json.dumps(gpu, indent=2), encoding="utf-8")
    return report


def print_report(report: dict[str, object]) -> None:
    try:
        from rich.console import Console
        from rich.table import Table
        con = Console()
        con.print(f"\n[bold cyan]Open Video Studio — Doctor[/bold cyan]  ({report['os']} · Python {report['python']} · {report['disk_free_gb']} GB free)")
        g = report["gpu"]
        con.print(f"GPU: [bold]{g['name']}[/bold]  →  Auto-profile: [green]{g['profile']}[/green] (whisper={g['whisper_model']}, enc={g['ffmpeg_encoder']}, blender_samples={g['blender_samples']})\n")
        t = Table(title="CLI & Desktop Tools")
        t.add_column("Tool", style="bold")
        t.add_column("Status")
        t.add_column("Path", overflow="fold")
        for k, v in report["cli_tools"].items():
            t.add_row(k, "[green]OK[/green]" if v else "[yellow]MISSING[/yellow]", v or "run install script")
        con.print(t)
        miss_py = [k for k, ok in report["python_packages"].items() if not ok]
        miss_f = [k for k, ok in report["ffmpeg_filters"].items() if not ok]
        miss_m = [k for k, ok in report["cc0_models_and_hdri"].items() if not ok]
        con.print(f"Python packages missing: [bold]{', '.join(miss_py) or 'none'}[/bold]")
        con.print(f"FFmpeg filters missing:  [bold]{', '.join(miss_f) or 'none'}[/bold]")
        con.print(f"CC0 assets missing:      [bold]{', '.join(miss_m) or 'none'}[/bold]")
        con.print(f"Presets: {len(report['presets'])}  |  LUTs: {len(report['luts'])}\n")
    except Exception:
        print(json.dumps(report, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write-profile", action="store_true")
    args = ap.parse_args()
    rep = run_report(write_profile=not args.no_write_profile)
    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        print_report(rep)


if __name__ == "__main__":
    main()
