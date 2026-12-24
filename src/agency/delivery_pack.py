#!/usr/bin/env python3
"""
One-Command Paid Client Delivery Package Builder (zero AI tokens).
Takes any finished master video and builds a clean, agency-grade handoff folder + ZIP:
  - 01_MASTER.mp4 (copy of approved master)
  - 02_THUMBNAIL_16x9.png & 03_COVER_9x16.png (auto-picked sharpest frame)
  - 04_SAFEZONE_PROOF.png (Reels/Shorts/TikTok UI overlay check)
  - 05_COLOR_SCOPES.png (Waveform / Vectorscope / RGB Parade)
  - 06_QA_REPORT.md (EBU R128 loudness, freeze check, specs)
  - 07_LICENSE_MANIFEST.txt (copyright compliance proof)
  - 08_DELIVERY_SUMMARY.md (clean client handover checklist)
  - Optional: 09_CAPTIONS.srt & 10_AD_COPY.txt if supplied
  -> Zips cleanly into deliveries/<client>_<project>_DELIVERY.zip!

Usage:
  python ovs.py deliver --client "Acme Cafe" --project "Promo_01" --video final.mp4 --title "FRESH ROAST"
"""
from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "media"))

from license_manifest import write_manifest  # noqa: E402
from project_sheet import write_project_sheet  # noqa: E402
from qa_report import run_qa  # noqa: E402
from safezone_proof import make_safezone_proof  # noqa: E402
from scopes_qc import generate_scopes  # noqa: E402
from thumbnail_maker import generate_thumbnails  # noqa: E402


def build_delivery_pack(
    client: str,
    project: str,
    video: Path,
    title: str,
    out_root: Path,
    accent: str = "#f5c96a",
    logo: Path | None = None,
    srt: Path | None = None,
    ad_copy: Path | None = None,
) -> Path:
    slug = f"{client}_{project}".replace(" ", "_")
    pack_dir = out_root / slug
    if pack_dir.exists():
        shutil.rmtree(pack_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)

    # 1. Master video
    shutil.copy2(video, pack_dir / f"01_MASTER_{video.name}")
    # 2. Thumbnails
    generate_thumbnails(video, pack_dir, title, accent, logo)
    # 3. Safe-zone proof
    make_safezone_proof(video, pack_dir / "04_SAFEZONE_PROOF.png", at_sec=1.0)
    # 4. Scopes proof
    generate_scopes(video, pack_dir / "05_COLOR_SCOPES.png", at_sec=1.0)
    # 5. QA report
    qa_tmp = pack_dir / "_qa"
    run_qa(video, qa_tmp, srt=srt)
    shutil.copy2(qa_tmp / "QA_REPORT.md", pack_dir / "06_QA_REPORT.md")
    shutil.rmtree(qa_tmp, ignore_errors=True)
    # 6. License manifest
    write_manifest(pack_dir / "07_LICENSE_MANIFEST.txt", client, project)
    # 7. Optional sidecars
    if srt and srt.exists():
        shutil.copy2(srt, pack_dir / "09_CAPTIONS.srt")
    if ad_copy and ad_copy.exists():
        shutil.copy2(ad_copy, pack_dir / "10_AD_COPY.txt")

    files = sorted(f.name for f in pack_dir.iterdir() if f.is_file())
    write_project_sheet(pack_dir / "08_DELIVERY_SUMMARY.md", client, project, files)

    zip_path = out_root / f"{slug}_DELIVERY.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pack_dir.iterdir()):
            if f.is_file():
                zf.write(f, arcname=f"{slug}/{f.name}")

    print(f"DELIVERY_PACK_OK: {zip_path} ({zip_path.stat().st_size:,} bytes, {len(files) + 1} files)")
    return zip_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", default="FINAL DELIVERY")
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--logo", default="")
    ap.add_argument("--srt", default="")
    ap.add_argument("--ad-copy", default="")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    out_root = Path(args.out_dir) if args.out_dir else (ROOT / "deliveries")
    build_delivery_pack(
        args.client, args.project, Path(args.video), args.title, out_root,
        args.accent, Path(args.logo) if args.logo else None,
        Path(args.srt) if args.srt else None,
        Path(args.ad_copy) if args.ad_copy else None,
    )


if __name__ == "__main__":
    main()
