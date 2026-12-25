#!/usr/bin/env python3
"""
Open Video Studio v5.6.0 — Cross-Platform Setup Pre-Flight Checker.
Inspects CPU, RAM, GPU encoders, free disk space, installed CLI tools, Python modules,
and local CC0 models so Setup_Open_Video_Studio.bat / setup.sh only installs what
is missing and compatible with the user's device. Zero paid APIs.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _disk_free_gb(path: Path) -> float:
    try:
        return round(shutil.disk_usage(path).free / (1024 ** 3), 1)
    except Exception:
        return 0.0


def _ram_total_gb() -> float:
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"],
                capture_output=True, text=True, timeout=6,
            ).stdout.strip()
            return round(int(out) / (1024 ** 3), 1) if out.isdigit() else 0.0
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=4).stdout.strip()
            return round(int(out) / (1024 ** 3), 1) if out.isdigit() else 0.0
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        for line in meminfo.splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return round(kb / (1024 ** 2), 1)
    except Exception:
        pass
    return 0.0


def _gpu_info() -> dict[str, object]:
    names: list[str] = []
    has_nvidia = False
    has_intel = False
    has_amd = False
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"],
                capture_output=True, text=True, timeout=6,
            ).stdout
            names = [ln.strip() for ln in out.splitlines() if ln.strip()]
        elif sys.platform == "darwin":
            names = [platform.machine() + " Apple GPU"]
        elif shutil.which("lspci"):
            out = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
            names = [ln.strip() for ln in out.splitlines() if any(k in ln for k in ("VGA", "3D controller", "Display"))]
    except Exception:
        pass
    joined = " ".join(names).lower()
    has_nvidia = "nvidia" in joined or bool(shutil.which("nvidia-smi"))
    has_intel = "intel" in joined
    has_amd = "amd" in joined or "radeon" in joined
    return {
        "names": names or ["Unknown GPU"],
        "has_nvidia": has_nvidia,
        "has_intel": has_intel,
        "has_amd": has_amd,
        "heavy_ai_recommended": has_nvidia or sys.platform == "darwin",
    }


def _check_internet(timeout: float = 2.0) -> bool:
    for host in ("pypi.org", "github.com"):
        try:
            with socket.create_connection((host, 443), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _has_tool(name: str, extra_names: list[str] | None = None) -> bool:
    for cand in [name, *(extra_names or [])]:
        if shutil.which(cand):
            return True
    return False


def _has_mod(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def gather() -> dict[str, object]:
    gpu = _gpu_info()
    tools = {
        "ffmpeg": _has_tool("ffmpeg"),
        "ffprobe": _has_tool("ffprobe"),
        "python": True,
        "node": _has_tool("node"),
        "hyperframes": _has_tool("hyperframes", ["hyperframes.cmd"]),
        "yt-dlp": _has_tool("yt-dlp"),
        "blender": _has_tool("blender"),
        "kdenlive": _has_tool("kdenlive"),
        "inkscape": _has_tool("inkscape"),
    }
    mods = {
        "cv2": _has_mod("cv2"),
        "numpy": _has_mod("numpy"),
        "PIL": _has_mod("PIL"),
        "scipy": _has_mod("scipy"),
        "faster_whisper": _has_mod("faster_whisper"),
        "rembg": _has_mod("rembg"),
        "librosa": _has_mod("librosa"),
        "soundfile": _has_mod("soundfile"),
        "pysubs2": _has_mod("pysubs2"),
    }
    models = {
        "yunet_face": (ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx").exists(),
        "rnnoise": (ROOT / "assets" / "models" / "sh.rnnn").exists(),
    }
    return {
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "cpu_cores": os.cpu_count() or 1,
        "ram_gb": _ram_total_gb(),
        "disk_free_gb": _disk_free_gb(ROOT),
        "online": _check_internet(),
        "gpu": gpu,
        "tools": tools,
        "modules": mods,
        "models": models,
    }


def main() -> None:
    report = gather()
    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
        return

    gpu = report["gpu"]
    print(f"  OS / Python : {report['os']} | Python {report['python_version']}")
    print(f"  CPU / RAM   : {report['cpu_cores']} threads | {report['ram_gb']} GB RAM")
    print(f"  GPU         : {', '.join(gpu['names'])}")
    print(f"  Free Disk   : {report['disk_free_gb']} GB free on {ROOT.drive or '/'}")
    print(f"  Internet    : {'ONLINE' if report['online'] else 'OFFLINE (already-installed tools will still work)'}")

    def _fmt(d: dict[str, bool]) -> str:
        return ", ".join(f"{k}={'OK' if v else 'MISS'}" for k, v in d.items())

    print(f"  CLI Tools   : {_fmt(report['tools'])}")
    print(f"  Python Mods : {_fmt(report['modules'])}")
    print(f"  CC0 Models  : {_fmt(report['models'])}")
    if report["disk_free_gb"] and report["disk_free_gb"] < 3.0:
        print("  [WARN] Less than 3 GB free disk space. Core mode (--core-only) recommended.")


if __name__ == "__main__":
    main()
