#!/usr/bin/env python3
"""
Client Project Handover & Scope Summary Sheet (zero AI tokens).
Generates a clean Markdown summary sheet (no guessed prices — strictly factual deliverables).
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path


def write_project_sheet(out_path: Path, client: str, project: str, files: list[str], notes: str = "") -> Path:
    lines = [
        f"# Delivery Summary — {project}",
        f"- **Client:** {client}",
        f"- **Delivered:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- **Total Files:** {len(files)}",
        "",
        "## Included Deliverables",
    ] + [f"- `{f}`" for f in files]
    if notes:
        lines += ["", "## Notes", notes]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PROJECT_SHEET_OK: {out_path}")
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--notes", default="")
    args = ap.parse_args()
    write_project_sheet(Path(args.out), args.client, args.project, args.file, args.notes)


if __name__ == "__main__":
    main()
