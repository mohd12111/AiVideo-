#!/usr/bin/env python3
"""
Open Video Studio — Desktop Installation & Setup Wizard Backend.

Pure-Python, loopback-only setup assistant that:
  1. Checks Python, .venv, pip requirement bundles, external CLI tools,
     WebView2 / pywebview desktop runtime, and CC0 local models.
  2. Installs selected Python requirement bundles & CC0 models in a background
     thread with live log streaming (polled via /api/wizard/job).
  3. Generates the Open Video Studio desktop app icon (.png / .ico).
  4. Creates native Windows Desktop & Start Menu shortcuts (or Linux .desktop).
  5. Persists wizard completion state in gitignored `profile.local.json`.
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

def _workspace_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "out" and (exe_dir.parent / "ovs.py").exists():
            return exe_dir.parent
        return exe_dir
    return Path(__file__).resolve().parents[2]


ROOT = _workspace_root()
SRC = ROOT / "src"
ASSETS_DIR = (
    Path(getattr(sys, "_MEIPASS", ROOT)) / "src" / "desktop" / "assets"
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent / "assets"
)
PROFILE_PATH = ROOT / "profile.local.json"

sys.path.insert(0, str(SRC / "core"))

COMPONENT_BUNDLES: list[dict[str, Any]] = [
    {
        "id": "core",
        "name": "Core Video Engine",
        "description": "numpy, pillow, opencv-python, scipy, scenedetect, auto-editor, rich, jsonschema",
        "req_file": "requirements-core.txt",
        "required": True,
        "check_modules": ["numpy", "PIL", "cv2", "scipy", "scenedetect", "rich", "jsonschema"],
    },
    {
        "id": "desktop",
        "name": "Native Desktop Window (pywebview)",
        "description": "Opens Open Video Studio in a native OS window via Edge WebView2 / WebKit",
        "req_file": "requirements-desktop.txt",
        "required": False,
        "check_modules": ["webview"],
    },
    {
        "id": "transcribe",
        "name": "Local Speech Transcription",
        "description": "faster-whisper for offline word-level captions & bilingual subtitles",
        "req_file": "requirements-transcribe.txt",
        "required": False,
        "check_modules": ["faster_whisper"],
    },
    {
        "id": "cutout",
        "name": "3D Actor Cutout (rembg ONNX)",
        "description": "Background removal for behind-actor spatial captions & depth layers",
        "req_file": "requirements-cutout.txt",
        "required": False,
        "check_modules": ["rembg", "onnxruntime"],
    },
    {
        "id": "audio",
        "name": "Studio Audio & Beat Sync",
        "description": "librosa, soundfile, soxr for beat detection & voice polish",
        "req_file": "requirements-audio.txt",
        "required": False,
        "check_modules": ["librosa", "soundfile"],
    },
]

_JOB_LOCK = threading.Lock()
_JOB_STATE: dict[str, Any] = {
    "running": False,
    "status": "idle",
    "task": "",
    "progress": 0,
    "logs": [],
    "error": "",
    "started_at": 0.0,
    "finished_at": 0.0,
}


def pick_python(gui: bool = False) -> str:
    """Return the preferred venv Python executable (optionally pythonw.exe on Windows)."""
    if os.name == "nt":
        exe = "pythonw.exe" if gui else "python.exe"
        cand = ROOT / ".venv" / "Scripts" / exe
        if cand.exists():
            return str(cand)
        if gui:
            alt = Path(sys.executable).with_name("pythonw.exe")
            if alt.exists():
                return str(alt)
    else:
        cand = ROOT / ".venv" / "bin" / "python"
        if cand.exists():
            return str(cand)
    return sys.executable


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _webview2_installed() -> bool:
    if os.name != "nt":
        return True
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\EdgeWebView\Application"),
        Path(r"C:\Program Files\Microsoft\EdgeWebView\Application"),
    ]
    return any(p.exists() for p in candidates)


def load_wizard_state() -> dict[str, Any]:
    if not PROFILE_PATH.exists():
        return {}
    try:
        data = json.loads(PROFILE_PATH.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_wizard_state(updates: dict[str, Any]) -> dict[str, Any]:
    data = load_wizard_state()
    data.update(updates)
    PROFILE_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def _check_cc0_models() -> dict[str, bool]:
    models_dir = ROOT / "assets" / "models"
    yunet = any(models_dir.glob("*yunet*.onnx")) if models_dir.exists() else False
    rnnoise = any(models_dir.glob("*.rnnn")) if models_dir.exists() else False
    return {"yunet": yunet, "rnnoise": rnnoise}


def _check_cli_tools() -> list[dict[str, Any]]:
    checks = [
        ("ffmpeg", "FFmpeg (video/audio engine)", True, "winget install Gyan.FFmpeg"),
        ("ffprobe", "FFprobe (media inspector)", True, "Included with FFmpeg"),
        ("auto-editor", "auto-editor (smart cuts)", False, "pip install auto-editor"),
        ("node", "Node.js (HyperFrames)", False, "winget install OpenJS.NodeJS.LTS"),
        ("blender", "Blender (3D overlays)", False, "winget install BlenderFoundation.Blender"),
        ("magick", "ImageMagick", False, "winget install ImageMagick.ImageMagick"),
        ("inkscape", "Inkscape (SVG vector)", False, "winget install Inkscape.Inkscape"),
        ("yt-dlp", "yt-dlp (reference fetch)", False, "winget install yt-dlp.yt-dlp"),
    ]
    out: list[dict[str, Any]] = []
    for binary, label, required, hint in checks:
        found = shutil.which(binary) is not None
        if not found and binary == "auto-editor":
            venv_bin = ROOT / ".venv" / ("Scripts/auto-editor.exe" if os.name == "nt" else "bin/auto-editor")
            found = venv_bin.exists()
        out.append({
            "id": binary,
            "name": label,
            "installed": found,
            "required": required,
            "install_hint": hint,
        })
    return out


def ensure_app_icon() -> dict[str, str]:
    """Generate a crisp dark + gold Open Video Studio icon (.png & .ico) if missing."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    png_path = ASSETS_DIR / "ovs_icon.png"
    ico_path = ASSETS_DIR / "ovs_icon.ico"
    if png_path.exists() and ico_path.exists():
        return {"png": str(png_path), "ico": str(ico_path)}
    try:
        from PIL import Image, ImageDraw, ImageFont

        size = 512
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # Rounded dark tile
        d.rounded_rectangle([16, 16, size - 16, size - 16], radius=104, fill=(10, 14, 21, 255), outline=(245, 201, 106, 255), width=18)
        # Inner play triangle in warm gold
        tri = [(190, 152), (190, 360), (366, 256)]
        d.polygon(tri, fill=(245, 201, 106, 255))
        # Subtle accent ring dot
        d.ellipse([362, 112, 410, 160], fill=(52, 211, 153, 255))
        img.save(png_path, format="PNG")
        img.save(ico_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    except Exception:
        return {"png": "", "ico": ""}
    return {"png": str(png_path), "ico": str(ico_path)}


def get_system_status() -> dict[str, Any]:
    """Return full diagnostic status for the desktop Installation Wizard UI."""
    state = load_wizard_state()
    venv_exists = (ROOT / ".venv").exists()
    models = _check_cc0_models()
    bundles = []
    for b in COMPONENT_BUNDLES:
        req_exists = (ROOT / b["req_file"]).exists()
        installed = all(_has_module(m) for m in b["check_modules"])
        bundles.append({
            **b,
            "installed": installed,
            "req_exists": req_exists,
        })
    cli_tools = _check_cli_tools()
    desktop_dir = Path.home() / "Desktop"
    shortcut_exists = (desktop_dir / "Open Video Studio.lnk").exists() if os.name == "nt" else (
        Path.home() / ".local" / "share" / "applications" / "open-video-studio.desktop"
    ).exists()

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "python_version": platform.python_version(),
        "python_path": pick_python(gui=False),
        "venv_exists": venv_exists,
        "workspace_root": str(ROOT),
        "clients_dir": str(ROOT / "clients"),
        "webview2_installed": _webview2_installed(),
        "pywebview_installed": _has_module("webview"),
        "pyinstaller_installed": _has_module("PyInstaller"),
        "wizard_completed": bool(state.get("desktop_wizard_completed")),
        "shortcut_exists": shortcut_exists,
        "cc0_models": models,
        "bundles": bundles,
        "cli_tools": cli_tools,
        "job": get_job_status(),
    }


def get_job_status() -> dict[str, Any]:
    with _JOB_LOCK:
        return dict(_JOB_STATE, logs=list(_JOB_STATE["logs"]))


def _append_log(line: str, progress: int | None = None) -> None:
    with _JOB_LOCK:
        _JOB_STATE["logs"].append(line.rstrip())
        if len(_JOB_STATE["logs"]) > 250:
            _JOB_STATE["logs"] = _JOB_STATE["logs"][-250:]
        if progress is not None:
            _JOB_STATE["progress"] = max(0, min(100, progress))


def _run_cmd_streaming(cmd: list[str]) -> int:
    _append_log(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        txt = line.strip()
        if txt:
            _append_log(txt)
    return proc.wait()


def start_install_job(bundle_ids: list[str], download_models: bool = False) -> dict[str, Any]:
    """Kick off background installation of selected Python bundles and/or CC0 models."""
    with _JOB_LOCK:
        if _JOB_STATE["running"]:
            return {"ok": False, "error": "An installation job is already running."}
        _JOB_STATE.update({
            "running": True,
            "status": "running",
            "task": "install_components",
            "progress": 5,
            "logs": ["Starting Open Video Studio setup job..."],
            "error": "",
            "started_at": time.time(),
            "finished_at": 0.0,
        })

    valid = {b["id"]: b for b in COMPONENT_BUNDLES}
    selected = [valid[bid] for bid in bundle_ids if bid in valid]

    def _worker() -> None:
        try:
            py = pick_python(gui=False)
            steps = len(selected) + (1 if download_models else 0)
            if steps == 0:
                _append_log("Nothing selected to install.", 100)
                with _JOB_LOCK:
                    _JOB_STATE.update({"running": False, "status": "done", "finished_at": time.time()})
                return

            done = 0
            for b in selected:
                req_path = ROOT / b["req_file"]
                if not req_path.exists():
                    _append_log(f"Skipping {b['name']}: {b['req_file']} not found.")
                    done += 1
                    continue
                _append_log(f"Installing {b['name']} ({b['req_file']})...", int(10 + 80 * (done / steps)))
                rc = _run_cmd_streaming([py, "-m", "pip", "install", "-r", str(req_path)])
                if rc != 0:
                    raise RuntimeError(f"pip install failed for {b['req_file']} (exit {rc})")
                done += 1
                _append_log(f"Installed {b['name']}.", int(10 + 80 * (done / steps)))

            if download_models:
                _append_log("Downloading free CC0 local models (YuNet + RNNoise)...", int(10 + 80 * (done / steps)))
                rc = _run_cmd_streaming([py, str(ROOT / "ovs.py"), "download"])
                if rc != 0:
                    _append_log(f"Model download returned exit code {rc} (you can retry later).")
                done += 1

            ensure_app_icon()
            _append_log("All selected components processed successfully.", 100)
            with _JOB_LOCK:
                _JOB_STATE.update({"running": False, "status": "done", "progress": 100, "finished_at": time.time()})
        except Exception as exc:
            _append_log(f"ERROR: {exc}")
            with _JOB_LOCK:
                _JOB_STATE.update({"running": False, "status": "error", "error": str(exc), "finished_at": time.time()})

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "status": "started"}


def create_shortcuts(desktop: bool = True, start_menu: bool = False) -> dict[str, Any]:
    """Create OS-native launcher shortcuts pointing to `ovs.py desktop`."""
    icons = ensure_app_icon()
    created: list[str] = []
    errors: list[str] = []

    if os.name == "nt":
        pyw = pick_python(gui=True)
        ovs_script = str(ROOT / "ovs.py")
        ico = icons.get("ico", "")

        def _make_lnk(lnk_path: Path) -> None:
            lnk_path.parent.mkdir(parents=True, exist_ok=True)
            ps = (
                "$ws = New-Object -ComObject WScript.Shell; "
                f"$s = $ws.CreateShortcut('{str(lnk_path).replace(chr(39), chr(39)*2)}'); "
                f"$s.TargetPath = '{pyw.replace(chr(39), chr(39)*2)}'; "
                f"$s.Arguments = '\"{ovs_script.replace(chr(39), chr(39)*2)}\" desktop'; "
                f"$s.WorkingDirectory = '{str(ROOT).replace(chr(39), chr(39)*2)}'; "
                "$s.Description = 'Open Video Studio Desktop'; "
            )
            if ico:
                ps += f"$s.IconLocation = '{ico.replace(chr(39), chr(39)*2)}'; "
            ps += "$s.Save()"
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or "PowerShell shortcut creation failed")

        targets = []
        if desktop:
            targets.append(Path.home() / "Desktop" / "Open Video Studio.lnk")
        if start_menu:
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                targets.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Open Video Studio.lnk")
        for t in targets:
            try:
                _make_lnk(t)
                created.append(str(t))
            except Exception as exc:
                errors.append(f"{t.name}: {exc}")
    else:
        py = pick_python(gui=False)
        entry = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Open Video Studio\n"
            "Comment=Local 4K Video Studio, Dashboard & Quotation Maker\n"
            f'Exec="{py}" "{ROOT / "ovs.py"}" desktop\n'
            f"Path={ROOT}\n"
            f"Icon={icons.get('png', '')}\n"
            "Terminal=false\n"
            "Categories=AudioVideo;Video;\n"
        )
        if desktop:
            p = Path.home() / "Desktop" / "open-video-studio.desktop"
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(entry, encoding="utf-8")
                p.chmod(0o755)
                created.append(str(p))
            except Exception as exc:
                errors.append(str(exc))
        if start_menu:
            p = Path.home() / ".local" / "share" / "applications" / "open-video-studio.desktop"
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(entry, encoding="utf-8")
                created.append(str(p))
            except Exception as exc:
                errors.append(str(exc))

    return {"ok": len(errors) == 0, "created": created, "errors": errors, "icon": icons.get("ico") or icons.get("png")}
