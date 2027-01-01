#!/usr/bin/env python3
"""
Commercial-Safe B-Roll Vault Fetcher for Open Video Studio (AiVideo-)
Supports Pexels Video API (free API key via PEXELS_API_KEY) and Pixabay Video API (PIXABAY_API_KEY).
Saves clips into categorized folders and logs attribution to assets/broll/ATTRIBUTION.md.
"""
import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "OpenVideoStudio-BRollFetcher/9.0"

def fetch_pexels(query: str, count: int, orientation: str, category: str):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        raise SystemExit("Set PEXELS_API_KEY in your environment (free at pexels.com/api).")
    url = f"https://api.pexels.com/videos/search?query={urllib.parse.quote(query)}&per_page={count}&orientation={orientation}"
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    out_dir = ROOT / category
    out_dir.mkdir(parents=True, exist_ok=True)
    attr_lines = []
    for vid in data.get("videos", []):
        files = sorted(vid.get("video_files", []), key=lambda f: f.get("width", 0), reverse=True)
        chosen = next((f for f in files if f.get("width", 0) <= 1920), files[0] if files else None)
        if not chosen:
            continue
        fname = f"pexels_{vid['id']}_{orientation}.mp4"
        dest = out_dir / fname
        urllib.request.urlretrieve(chosen["link"], dest)
        author = vid.get("user", {}).get("name", "Pexels Creator")
        attr_lines.append(f"- `{category}/{fname}` — {author} ({vid.get('url')}) [Pexels License]")
        print(f"Downloaded {dest}")
    if attr_lines:
        attr_file = ROOT / "ATTRIBUTION.md"
        with open(attr_file, "a", encoding="utf-8") as f:
            f.write("\n".join(attr_lines) + "\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Fetch commercial-safe B-roll into categorized AiVideo- folders.")
    p.add_argument("query", help="Search query, e.g. 'precision machinery steel'")
    p.add_argument("--category", default="industrial", choices=["industrial", "tech-office", "lifestyle", "abstract-bg", "food-retail", "india-business"])
    p.add_argument("--orientation", default="portrait", choices=["portrait", "landscape", "square"])
    p.add_argument("--count", type=int, default=3)
    args = p.parse_args()
    fetch_pexels(args.query, args.count, args.orientation, args.category)
