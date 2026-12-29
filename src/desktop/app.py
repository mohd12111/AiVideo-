#!/usr/bin/env python3
"""
Open Video Studio — Native Desktop Application Launcher.

Starts the local loopback dashboard server (127.0.0.1) in a daemon thread and
opens it inside a dedicated desktop window:
  1. Preferred: `pywebview` native window (Edge WebView2 on Windows, WebKit on macOS)
  2. Fallback:  Edge / Chrome standalone `--app=` window (no tabs, no URL bar)
  3. Final:     Default system browser

Usage:
  python ovs.py desktop [--wizard] [--port 0]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

LOG_PATH = Path(os.environ.get("TEMP", str(Path.home()))) / "ovs_desktop.log"


def _log(msg: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _show_error(title: str, message: str) -> None:
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
        except Exception:
            pass


# PyInstaller `console=False` sets stdout/stderr to None; redirect safely so print() never crashes.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

def _workspace_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "out" and (exe_dir.parent / "ovs.py").exists():
            return exe_dir.parent
        return exe_dir
    return Path(__file__).resolve().parents[2]


ROOT = _workspace_root()
sys.path.insert(0, str(ROOT / "src" / "dashboard"))
sys.path.insert(0, str(ROOT / "src" / "desktop"))

import server as dashboard_server  # noqa: E402
import wizard  # noqa: E402


def _find_chromium_app_browser() -> str | None:
    """Locate Edge or Chrome for standalone --app= desktop window fallback."""
    candidates: list[str] = []
    if os.name == "nt":
        for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(env_key, "")
            if not base:
                continue
            candidates.extend([
                str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            ])
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                candidates.append(found)
    for c in candidates:
        if Path(c).exists():
            return c
    return None


def launch_desktop(port: int = 8765, force_wizard: bool = False) -> int:
    # Set explicit Windows AppUserModelID so Taskbar & Task Manager show our blue app icon (not Python's).
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OpenVideoStudio.Desktop.8.6")
        except Exception:
            pass
    icons = wizard.ensure_app_icon()
    settings = wizard.get_studio_settings()
    open_wizard = force_wizard
    bind_host = "0.0.0.0" if settings.get("allow_mobile_lan", True) else "127.0.0.1"

    try:
        srv = dashboard_server.create_server(bind_host, port)
    except OSError:
        srv = dashboard_server.create_server(bind_host, 0)
    bound_port = srv.server_address[1]
    base_url = f"http://127.0.0.1:{bound_port}"
    target_url = f"{base_url}/?wizard=1" if open_wizard else base_url

    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()

    # Wait briefly for socket readiness
    time.sleep(0.15)
    print(f"OVS_DESKTOP_RUNNING: {target_url}")

    # 1. Preferred: native OS window via pywebview (Edge WebView2 / WebKit)
    try:
        import webview  # type: ignore

        win_kwargs = {
            "title": "Open Video Studio Desktop",
            "url": target_url,
            "width": 1360,
            "height": 860,
            "min_size": (980, 640),
            "resizable": True,
            "background_color": "#f4f7fb",
        }
        webview.create_window(**win_kwargs)
        start_kwargs = {}
        icon_key = "ico" if os.name == "nt" else "png"
        if icons.get(icon_key) and Path(icons[icon_key]).exists():
            start_kwargs["icon"] = icons[icon_key]
        _log(f"Launching pywebview window: {target_url}")
        webview.start(**start_kwargs)
        srv.shutdown()
        srv.server_close()
        return 0
    except ImportError:
        pass
    except Exception as exc:
        print(f"pywebview fallback ({exc}); launching standalone app window...")

    # 2. Fallback: Edge / Chrome standalone --app= desktop window (no browser chrome)
    browser = _find_chromium_app_browser()
    if browser:
        profile_dir = ROOT / "tools" / "desktop_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            browser,
            f"--app={target_url}",
            "--window-size=1360,860",
            f"--user-data-dir={profile_dir}",
            "--disable-features=TranslateUI",
        ]
        print(f"Opening standalone desktop window via {Path(browser).name}...")
        proc = subprocess.Popen(cmd)
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
        finally:
            srv.shutdown()
            srv.server_close()
        return 0

    # 3. Final fallback: system browser until Ctrl+C
    import webbrowser

    webbrowser.open(target_url)
    print("Install pywebview (`pip install -r requirements-desktop.txt`) for a native OS window. Ctrl+C to stop.")
    try:
        while srv_thread.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
    return 0


def main() -> None:
    try:
        _log("Starting Open Video Studio Desktop...")
        ap = argparse.ArgumentParser(description="Open Video Studio — Native Desktop App Launcher")
        ap.add_argument("--port", type=int, default=0, help="Loopback port (0 = auto-pick free port)")
        ap.add_argument("--wizard", action="store_true", help="Open the Installation & Setup Wizard immediately")
        args = ap.parse_args()
        code = launch_desktop(port=args.port, force_wizard=args.wizard)
        _log(f"Exited cleanly with code {code}")
        sys.exit(code)
    except Exception:
        tb = traceback.format_exc()
        _log(f"FATAL:\n{tb}")
        _show_error("Open Video Studio — Startup Error", f"Failed to start.\n\nLog saved to:\n{LOG_PATH}\n\n{tb[-500:]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
