#!/usr/bin/env python3
"""
100% Local Offline Product / Subject Background Removal (rembg)
Works for any product or business (parts, bottles, shoes, devices, people). Zero API tokens.

Usage:
  python scripts/local_cutout.py input.jpg output.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline background removal using rembg.")
    parser.add_argument("input", help="Input image path")
    parser.add_argument("output", help="Output transparent PNG path")
    args = parser.parse_args()

    src = Path(args.input).resolve()
    dst = Path(args.output).resolve()
    if not src.exists():
        print(f"ERROR: File not found: {src}", file=sys.stderr)
        return 1
    dst.parent.mkdir(parents=True, exist_ok=True)

    try:
        from rembg import remove
    except ImportError:
        print("ERROR: Optional package 'rembg' is not installed. Run: pip install -r requirements-cutout.txt", file=sys.stderr)
        return 1

    data = src.read_bytes()
    out = remove(data)
    dst.write_bytes(out)
    print(f"Saved transparent cutout: {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
