#!/usr/bin/env python3
"""
Safe Local HTTP 206 Byte-Range Media Streamer.
Serves MP4/MOV/WAV/MP3/PNG/JPG/HTML proofs straight into the app's <video>/<img> players,
strictly scoped INSIDE `clients/` and `assets/` (blocks arbitrary filesystem access with 403!).
"""
from __future__ import annotations

import mimetypes
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")
CHUNK = 512 * 1024


def resolve_safe_media(rel_path: str, allowed_roots: list[Path]) -> Path | None:
    if not rel_path:
        return None
    cand = Path(rel_path)
    if not cand.is_absolute():
        cand = allowed_roots[0].parent / rel_path
    try:
        resolved = cand.resolve()
    except Exception:
        return None
    for root in allowed_roots:
        try:
            rr = root.resolve()
            if rr in resolved.parents or resolved == rr:
                return resolved if resolved.is_file() else None
        except Exception:
            continue
    return None


def serve_media(handler: BaseHTTPRequestHandler, target: Path, download: bool = False) -> None:
    size = target.stat().st_size
    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    rng = handler.headers.get("Range")
    if rng and not download:
        m = RANGE_RE.match(rng.strip())
        if m:
            s_raw, e_raw = m.group(1), m.group(2)
            start = int(s_raw) if s_raw else 0
            end = int(e_raw) if e_raw else size - 1
            start = max(0, min(start, size - 1))
            end = max(start, min(end, size - 1))
            length = end - start + 1
            handler.send_response(206)
            handler.send_header("Content-Type", ctype)
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            handler.send_header("Content-Length", str(length))
            handler.end_headers()
            with target.open("rb") as fh:
                fh.seek(start)
                left = length
                while left > 0:
                    buf = fh.read(min(CHUNK, left))
                    if not buf:
                        break
                    try:
                        handler.wfile.write(buf)
                    except BrokenPipeError:
                        break
                    left -= len(buf)
            return

    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Accept-Ranges", "bytes")
    if download:
        safe_dl = re.sub(r'[^a-zA-Z0-9._\- ]', "_", target.name)
        handler.send_header("Content-Disposition", f'attachment; filename="{safe_dl}"')
    handler.send_header("Content-Length", str(size))
    handler.end_headers()
    with target.open("rb") as fh:
        while True:
            buf = fh.read(CHUNK)
            if not buf:
                break
            try:
                handler.wfile.write(buf)
            except BrokenPipeError:
                break
