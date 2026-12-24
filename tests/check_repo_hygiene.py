#!/usr/bin/env python3
"""
Git-backed repository privacy, license & portability hygiene scanner (v3.3.0).
Checks:
  1. EVERY Git-tracked file (`git ls-files -z`) — ZERO blind skips on clients/ or tools/!
  2. Unignored untracked files (`git ls-files --others --exclude-standard -z`) before `git add`.
  3. Explicit hard-fail if ANY file inside private roots (`clients/`, `tools/`, `deliveries/`,
     `invoices/`, legacy `01..07`, `assets/models|hdri|audio/`) is tracked by Git.
  4. Falls back cleanly to filesystem scan if run outside a Git repository (e.g. ZIP download).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".wav", ".mp3", ".m4a", ".flac", ".aac",
    ".hdr", ".exr", ".onnx", ".rnnn", ".glb", ".obj", ".stl", ".blend", ".edl", ".otio",
    ".env", ".key", ".pem",
}
PRIVATE_PREFIXES = (
    "clients/", "tools/", "deliveries/", "invoices/",
    "01_raw_uploads/", "02_merged_rough_cuts/", "03_analysis_and_scripts/",
    "04_assets_and_elements/", "05_project_scenes/", "06_previews/", "07_final_exports/",
    "assets/models/", "assets/hdri/", "assets/audio/",
)
MAX_BYTES = 2 * 1024 * 1024
BAD_PATTERNS = [
    re.compile(r"f:\\\\?video editing", re.I),
    re.compile(r"\bBMT\s*Impex\b", re.I),
    re.compile(r"\bRajendra\s+Bane\b", re.I),
    re.compile(r"OPENAI_API_KEY\s*=\s*['\"]?sk-", re.I),
]
TEXT_EXTS = {".py", ".js", ".ts", ".json", ".md", ".html", ".css", ".ps1", ".sh", ".yml", ".yaml", ".toml", ".txt", ".bat"}
SKIP_FS_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}


def _git_files(args: list[str]) -> list[str] | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", *args], capture_output=True, check=True)
        raw = r.stdout.decode("utf-8", errors="ignore")
        return [p for p in raw.split("\0") if p]
    except Exception:
        return None


def _check_file(rel: str, check_private_prefix: bool) -> list[str]:
    issues: list[str] = []
    norm = rel.replace("\\", "/")
    if norm == "tests/check_repo_hygiene.py":
        return issues
    if check_private_prefix and norm.startswith(PRIVATE_PREFIXES):
        issues.append(f"PRIVATE_PATH_NOT_IGNORED: {norm}")
    path = ROOT / norm
    if not path.is_file():
        return issues
    if path.suffix.lower() in FORBIDDEN_EXTS:
        issues.append(f"FORBIDDEN_FILE: {norm}")
    if path.stat().st_size > MAX_BYTES:
        issues.append(f"OVERSIZED ({path.stat().st_size:,} bytes): {norm}")
    if path.suffix.lower() in TEXT_EXTS:
        txt = path.read_text(encoding="utf-8", errors="ignore")
        for pat in BAD_PATTERNS:
            if pat.search(txt):
                issues.append(f"BAD_PATTERN ({pat.pattern}): {norm}")
    return issues


def scan() -> tuple[str, list[str]]:
    tracked = _git_files([])
    if tracked is not None:
        untracked = _git_files(["--others", "--exclude-standard"]) or []
        issues: list[str] = []
        for rel in tracked:
            issues.extend(_check_file(rel, check_private_prefix=True))
        for rel in untracked:
            issues.extend(_check_file(rel, check_private_prefix=True))
        return f"git ({len(tracked)} tracked, {len(untracked)} untracked-unignored)", issues

    # Fallback when downloaded as ZIP without .git
    issues = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_FS_DIRS for part in path.parts):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(PRIVATE_PREFIXES) or rel in ("profile.local.json", "state.json"):
            continue
        issues.extend(_check_file(rel, check_private_prefix=False))
    return "filesystem-fallback", issues


def main() -> None:
    mode, issues = scan()
    if issues:
        print(f"HYGIENE_FAIL [{mode}]:")
        for i in issues:
            print(f"  - {i}")
        sys.exit(1)
    print(f"HYGIENE_OK [{mode}]: 0 leaks, 0 oversized files, 0 hardcoded private paths.")


if __name__ == "__main__":
    main()
