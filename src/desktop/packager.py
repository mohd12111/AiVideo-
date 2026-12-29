#!/usr/bin/env python3
"""
Open Video Studio — Desktop EXE & Windows Installation Wizard Packager.

Generates:
  1. App icon: `src/desktop/assets/ovs_icon.ico` & `ovs_icon.png`
  2. PyInstaller spec: `packaging/open_video_studio.spec`
  3. Inno Setup Windows Installer Wizard script: `packaging/OpenVideoStudio.iss`

Usage:
  python ovs.py build-desktop                # Generate icon, .spec, and .iss installer script
  python ovs.py build-desktop --build-exe    # Also run PyInstaller if installed
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "out"
sys.path.insert(0, str(ROOT / "src" / "desktop"))

import wizard  # noqa: E402

APP_NAME = "Open Video Studio"
APP_VERSION = "8.6.0"


def write_pyinstaller_spec(icon_path: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    spec_path = OUT_DIR / "open_video_studio.spec"
    icon_repr = repr(icon_path) if icon_path else "None"
    spec = f'''# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
a = Analysis(
    [str(ROOT / "src" / "desktop" / "app.py")],
    pathex=[str(ROOT / "src" / "dashboard"), str(ROOT / "src" / "desktop"), str(ROOT / "src" / "core"), str(ROOT / "src" / "agency")],
    datas=[
        (str(ROOT / "src" / "dashboard" / "static"), "src/dashboard/static"),
        (str(ROOT / "src" / "desktop" / "assets"), "src/desktop/assets"),
        (str(ROOT / "presets"), "presets"),
        (str(ROOT / "requirements-core.txt"), "."),
        (str(ROOT / "requirements-desktop.txt"), "."),
        (str(ROOT / "requirements-transcribe.txt"), "."),
        (str(ROOT / "requirements-cutout.txt"), "."),
        (str(ROOT / "requirements-audio.txt"), "."),
    ],
    hiddenimports=[
        "webview",
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
        "clr",
        "pythonnet",
        "brand_kit",
        "quotation_maker",
        "paths",
        "versioning",
        "wizard",
        "server",
    ],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OpenVideoStudio",
    console=False,
    icon={icon_repr},
)
'''
    spec_path.write_text(spec, encoding="utf-8")
    return spec_path


def write_inno_setup_script(icon_path: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    iss_path = OUT_DIR / "OpenVideoStudio.iss"
    icon_line = ""
    if icon_path:
        try:
            rel_ico = Path(icon_path).resolve().relative_to(ROOT.resolve())
            icon_line = f"SetupIconFile=..\\{rel_ico.as_posix().replace('/', chr(92))}\n"
        except ValueError:
            icon_line = f"SetupIconFile={icon_path}\n"
    iss = f"""; Open Video Studio v{APP_VERSION} — Windows Installation Wizard (Inno Setup)
; Build with: iscc out\\OpenVideoStudio.iss

[Setup]
AppName={APP_NAME}
AppVersion={APP_VERSION}
DefaultDirName={{localappdata}}\\OpenVideoStudio
DefaultGroupName={APP_NAME}
OutputDir=.
OutputBaseFilename=OpenVideoStudio-Setup-{APP_VERSION}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
{icon_line}
[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "OpenVideoStudio.exe"; DestDir: "{{app}}"; Flags: ignoreversion

[Icons]
Name: "{{group}}\\{APP_NAME}"; Filename: "{{app}}\\OpenVideoStudio.exe"
Name: "{{commondesktop}}\\{APP_NAME}"; Filename: "{{app}}\\OpenVideoStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{{app}}\\OpenVideoStudio.exe"; Parameters: "--wizard"; Description: "Launch {APP_NAME} Setup Wizard"; Flags: nowait postinstall skipifsilent
"""
    iss_path.write_text(iss, encoding="utf-8")
    return iss_path


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Open Video Studio Desktop EXE & Installer Wizard assets")
    ap.add_argument("--build-exe", action="store_true", help="Invoke PyInstaller immediately if installed")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    icons = wizard.ensure_app_icon()
    spec_path = write_pyinstaller_spec(icons.get("ico", ""))
    iss_path = write_inno_setup_script(icons.get("ico", ""))
    (OUT_DIR / "README.txt").write_text(
        f"Open Video Studio v{APP_VERSION} — Setup Output Folder\n"
        "=================================================\n\n"
        "This folder holds the compiled desktop app & installer:\n"
        f"  - out\\OpenVideoStudio.exe               (standalone desktop app)\n"
        f"  - out\\OpenVideoStudio-Setup-{APP_VERSION}.exe  (Windows Installation Wizard via Inno Setup)\n\n"
        "To build:\n"
        "  1. pip install -r requirements-desktop.txt pyinstaller\n"
        "  2. python ovs.py build-desktop --build-exe\n"
        "  3. (Optional) iscc out\\OpenVideoStudio.iss\n",
        encoding="utf-8",
    )
    print(f"OUT_DIR: {OUT_DIR}")
    print(f"ICON_OK: {icons.get('ico') or icons.get('png')}")
    print(f"SPEC_OK: {spec_path}")
    print(f"ISS_OK:  {iss_path}")

    has_pyinstaller = importlib.util.find_spec("PyInstaller") is not None
    has_iscc = shutil.which("iscc") is not None

    if args.build_exe:
        if not has_pyinstaller:
            print("PyInstaller is not installed. Run: pip install pyinstaller")
            sys.exit(1)
        rc = subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--clean",
                "--noconfirm",
                "--distpath",
                str(OUT_DIR),
                "--workpath",
                str(ROOT / "build" / "pyinstaller"),
                str(spec_path),
            ],
            cwd=str(ROOT),
        ).returncode
        if rc != 0:
            sys.exit(rc)
        print(f"EXE_BUILT: {OUT_DIR / 'OpenVideoStudio.exe'}")
        if has_iscc:
            rc2 = subprocess.run(["iscc", str(iss_path)], cwd=str(ROOT)).returncode
            if rc2 == 0:
                print(f"INSTALLER_BUILT: {OUT_DIR / f'OpenVideoStudio-Setup-{APP_VERSION}.exe'}")
    else:
        print("\nNext steps to compile standalone installer into out\\:")
        print("  1. pip install pywebview pyinstaller")
        print("  2. python ovs.py build-desktop --build-exe")
        print("  3. (Optional Windows Setup Wizard) Install Inno Setup and run: iscc out\\OpenVideoStudio.iss")


if __name__ == "__main__":
    main()
