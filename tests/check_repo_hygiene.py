#!/usr/bin/env python3
"""
Repository privacy, license & portability hygiene scanner.
Fails CI or local check if any tracked/unignored file is:
  - Media / binary asset (.mp4, .wav, .mp3, .hdr, .onnx, .rnnn, .glb, etc.)
  - Oversized (> 2 MB)
  - Secret file (.env, .key, .pem)
  - Contains hardcoded local drive paths (e.g. f:\\video editing) or private sample client names
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".wav", ".mp3", ".m4a", ".flac", ".aac",
    ".hdr", ".exr", ".onnx", ".rnnn", ".glb", ".obj", ".stl", ".blend", ".edl", ".otio",
    ".env", ".key", ".pem",
}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
SKIP_PREFIXES = (
    "01_raw_uploads/", "02_merged_rough_cuts/", "03_analysis_and_scripts/",
    "04_assets_and_elements/", "05_project_scenes/", "06_previews/", "07_final_exports/",
    "assets/models/", "assets/hdri/", "assets/audio/", "tools/",
    "clients/", "deliveries/", "invoices/",
)
MAX_BYTES = 2 * 1024 * 1024
BAD_PATTERNS = [
    re.compile(r"f:\\\\?video editing", re.I),
    re.compile(r"\bBMT\s*Impex\b", re.I),
    re.compile(r"\bRajendra\s+Bane\b", re.I),
    re.compile(r"OPENAI_API_KEY\s*=\s*['\"]?sk-", re.I),
]
TEXT_EXTS = {".py", ".js", ".ts", ".json", ".md", ".html", ".css", ".ps1", ".sh", ".yml", ".yaml", ".toml", ".txt", ".bat"}


def scan() -> list[str]:
    issues: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(SKIP_PREFIXES) or rel in ("profile.local.json", "state.json"):
            continue
        if rel == "tests/check_repo_hygiene.py":
            continue
        if path.suffix.lower() in FORBIDDEN_EXTS:
            issues.append(f"FORBIDDEN_FILE: {rel}")
        if path.stat().st_size > MAX_BYTES:
            issues.append(f"OVERSIZED ({path.stat().st_size:,} bytes): {rel}")
        if path.suffix.lower() in TEXT_EXTS:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            for pat in BAD_PATTERNS:
                if pat.search(txt):
                    issues.append(f"BAD_PATTERN ({pat.pattern}): {rel}")
    return issues


def main() -> None:
    issues = scan()
    if issues:
        print("HYGIENE_FAIL:")
        for i in issues:
            print(f"  - {i}")
        sys.exit(1)
    print("HYGIENE_OK: 0 leaks, 0 oversized files, 0 hardcoded private paths.")


if __name__ == "__main__":
    main()
