#!/usr/bin/env python3
"""
Open Video Studio v7.0.0 — Canonical Auto-Versioning Engine.
Single source of truth for non-destructive video naming across EVERY stage:
  - Cuts:          {stem}_v{N}_CUT.mp4
  - Preview (WM):  {stem}_v{N}_PREVIEW_WM.mp4  (+ .meta.json)
  - Final Export:  {stem}_v{N}_FINAL.mp4       (+ .meta.json)
  - Merged clips:  {stem}_MERGED_v{N}.mp4
  - Audio clean:   {stem}_AUDIO_CLEAN_v{N}.mp4
  - Review draft:  {stem}_v{N}_PREVIEW_WM.mp4

Guarantees:
  - Never overwrites an existing edit, cut, preview, merge, or final export.
  - Strips stacked suffixes so names never become `clip_EDIT_v1_EDIT_v2`.
  - Reads existing files across all episode folders AND `.meta.json` lineage.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
_VER_RE = re.compile(r"(?:^|[_\-\s])v(\d+)(?:$|[_\-\s.])", re.IGNORECASE)

# Order matters: strip known pipeline suffixes repeatedly until stable
_SUFFIX_PATTERNS = [
    re.compile(r"_(?:PREVIEW_WM|PREVIEW|EDIT_CLEAN|EDIT|CLEAN|FINAL|CUT|MERGED|AUDIO_CLEAN|WM|SMOOTH|DRAFT)$", re.IGNORECASE),
    re.compile(r"_v\d+$", re.IGNORECASE),
    re.compile(r"_\d{6}$"),  # legacy HHMMSS suffix from old merge
]


def clean_base_stem(name_or_stem: str, max_len: int = 40) -> str:
    """Return a clean, safe, de-versioned base stem with zero stacked suffixes."""
    stem = Path(str(name_or_stem or "video")).stem
    safe = re.sub(r"[^a-zA-Z0-9_\-]+", "_", stem).strip("_-")
    if not safe:
        return "video"
    for _ in range(8):
        prev = safe
        for pat in _SUFFIX_PATTERNS:
            safe = pat.sub("", safe).strip("_-")
        if safe == prev:
            break
    safe = re.sub(r"_+", "_", safe).strip("_-")
    return (safe or "video")[:max_len].rstrip("_-") or "video"


def extract_version(name_or_stem: str) -> int | None:
    """Extract numeric version (e.g. `_v3_PREVIEW_WM.mp4` -> 3), or None if unversioned."""
    stem = Path(str(name_or_stem or "")).stem
    matches = _VER_RE.findall(stem)
    if not matches:
        return None
    try:
        v = int(matches[-1])
        return v if v > 0 else None
    except ValueError:
        return None


def max_existing_version(base_stem: str, dirs: Iterable[Path]) -> int:
    """Scan directories & `.meta.json` sidecars for the highest version of `base_stem`."""
    target = clean_base_stem(base_stem).lower()
    highest = 0
    for d in dirs:
        if not d or not d.exists() or not d.is_dir():
            continue
        for f in d.iterdir():
            if not f.is_file():
                continue
            ext = f.suffix.lower()
            if ext in _VIDEO_EXTS:
                f_base = clean_base_stem(f.name).lower()
                if f_base == target:
                    v = extract_version(f.name)
                    if v and v > highest:
                        highest = v
                    elif highest == 0 and any(tok in f.stem.upper() for tok in ("_FINAL", "_PREVIEW", "_EDIT", "_CUT")):
                        # Existing unversioned output counts as v1 so the next one becomes v2!
                        highest = max(highest, 1)
                    side = f.with_suffix(".meta.json")
                    if side.exists():
                        try:
                            mv = int(json.loads(side.read_text(encoding="utf-8")).get("version") or 0)
                            if mv > highest:
                                highest = mv
                        except Exception:
                            pass
    return highest


def next_version(base_stem: str, dirs: Iterable[Path], *, min_version: int = 1) -> int:
    """Return the guaranteed-unique next version integer (max_existing + 1)."""
    return max(min_version, max_existing_version(base_stem, dirs) + 1)


def format_versioned_path(dest_dir: Path, base_stem: str, version: int, suffix_tag: str, ext: str = ".mp4") -> Path:
    """Build `{dest_dir}/{stem}_v{version}_{suffix_tag}{ext}`, bumping if somehow occupied."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = clean_base_stem(base_stem)
    tag = re.sub(r"[^A-Z0-9_]", "_", suffix_tag.upper()).strip("_")
    v = max(1, int(version))
    while True:
        name = f"{stem}_v{v}_{tag}{ext}" if tag else f"{stem}_v{v}{ext}"
        cand = dest_dir / name
        if not cand.exists():
            return cand
        v += 1


def allocate_edit_pair(
    source_path: Path,
    cuts_dir: Path,
    prev_dir: Path,
    final_dir: Path | None = None,
    *,
    min_version: int = 1,
) -> tuple[str, int, Path, Path]:
    """Allocate a fresh non-colliding `(base_stem, version, clean_cut_path, preview_wm_path)`."""
    base_stem = clean_base_stem(source_path.name)
    scan_dirs = [d for d in (cuts_dir, prev_dir, final_dir) if d is not None]
    ver = next_version(base_stem, scan_dirs, min_version=min_version)
    cuts_dir.mkdir(parents=True, exist_ok=True)
    prev_dir.mkdir(parents=True, exist_ok=True)
    while True:
        cut_out = cuts_dir / f"{base_stem}_v{ver}_CUT.mp4"
        prev_out = prev_dir / f"{base_stem}_v{ver}_PREVIEW_WM.mp4"
        if not cut_out.exists() and not prev_out.exists():
            return base_stem, ver, cut_out, prev_out
        ver += 1


def allocate_final_path(
    preview_path: Path,
    final_dir: Path,
    *,
    preferred_version: int | None = None,
) -> tuple[str, int, Path]:
    """Allocate a clean non-overwriting `{stem}_v{N}_FINAL.mp4` inside `final_dir`."""
    base_stem = clean_base_stem(preview_path.name)
    ver = preferred_version or extract_version(preview_path.name) or next_version(base_stem, [final_dir])
    final_out = format_versioned_path(final_dir, base_stem, ver, "FINAL", ".mp4")
    # Extract actual allocated version in case a collision bumped it
    actual_ver = extract_version(final_out.name) or ver
    return base_stem, actual_ver, final_out


def tag_latest_flags(items: list[dict]) -> None:
    """Annotate list of file entry dicts in-place with `version`, `base_stem`, and `is_latest`."""
    latest_by_stem: dict[str, tuple[int, float]] = {}
    for it in items:
        if it.get("kind") != "video":
            continue
        em = it.get("edit_meta") or {}
        v = extract_version(it.get("name") or "") or (int(em.get("version")) if str(em.get("version") or "").isdigit() else None)
        stem = clean_base_stem(it.get("name") or "").lower()
        it["base_stem"] = stem
        if v is not None:
            it["version"] = v
        mt = float(it.get("mtime") or 0.0)
        cur = latest_by_stem.get(stem)
        score_key = (v or 0, mt)
        if cur is None or score_key > cur:
            latest_by_stem[stem] = score_key

    for it in items:
        if it.get("kind") != "video":
            continue
        stem = it.get("base_stem") or clean_base_stem(it.get("name") or "").lower()
        best = latest_by_stem.get(stem)
        cur_key = (it.get("version") or 0, float(it.get("mtime") or 0.0))
        it["is_latest"] = (best is None) or (cur_key == best)
