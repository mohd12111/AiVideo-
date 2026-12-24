#!/usr/bin/env python3
"""
Copyright & License Manifest Generator (zero AI tokens).
Produces LICENSE_MANIFEST.txt for every paid client delivery documenting the exact
open-source tools, LUTs, and CC0 models used (protecting clients from strikes).

Usage:
  python ovs.py license-manifest --client "Acme" --project "Launch" --out LICENSE_MANIFEST.txt
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path


def write_manifest(out_path: Path, client: str, project: str, extra_assets: list[str] | None = None) -> Path:
    lines = [
        "============================================================",
        "  ASSET & SOFTWARE LICENSE MANIFEST",
        "============================================================",
        f"Client   : {client}",
        f"Project  : {project}",
        f"Date     : {datetime.now().strftime('%Y-%m-%d')}",
        "",
        "Core Open-Source Processing Toolchain:",
        "  - Open Video Studio Engine  | MIT License",
        "  - FFmpeg                    | LGPL / GPL",
        "  - Blender 3D (if used)      | GPL (rendered output owned by creator/client)",
        "  - faster-whisper (captions) | MIT License",
        "  - OpenCV / YuNet            | Apache-2.0 / MIT",
        "  - Poly Haven Studio HDRIs   | CC0 1.0 Public Domain",
        "  - Original 3D .cube LUTs    | MIT License (math-generated)",
        "",
        "Third-Party Music / SFX / Stock Footage:",
    ]
    if extra_assets:
        lines.extend(f"  - {a}" for a in extra_assets)
    else:
        lines.append("  - Confirm license source for any custom music, SFX, or stock clips added.")
    lines += [
        "",
        "Raw Client Uploads: Owned by client / provided with authorization.",
        "============================================================",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"LICENSE_MANIFEST_OK: {out_path}")
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--asset", action="append", default=[])
    args = ap.parse_args()
    write_manifest(Path(args.out), args.client, args.project, args.asset)


if __name__ == "__main__":
    main()
