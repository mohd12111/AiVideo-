#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Taste Memory (Learns From Your Approved Plan Edits).

100% local, zero AI tokens. Like an assistant editor who remembers your style
after 2–3 videos:
  - Diffs an auto-generated draft plan (`draft_baseline.json`) against the user's
    edited/approved `pre_edit_plan.json`.
  - Records every explicit preference change into gitignored
    `clients/<client>/taste_memory.json` (with counts & recency).
  - Pre-applies learned taste preferences when generating future plans for that
    client (unless `--no-taste` is passed or the user supplies an explicit CLI override).

Usage:
  python ovs.py taste show --client acme
  python ovs.py taste diff --draft draft.json --approved pre_edit_plan.json --client acme
  python ovs.py taste reset --client acme
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, safe_slug  # noqa: E402

TRACKED_FIELDS: dict[str, tuple[str, ...]] = {
    "engine": ("settings", "engine"),
    "caption_style": ("settings", "captions", "style"),
    "caption_type": ("settings", "captions", "type"),
    "caption_placement": ("settings", "captions", "placement"),
    "camera_style": ("settings", "camera_and_focus", "default_style"),
    "focus_mode": ("settings", "camera_and_focus", "focus_mode"),
    "transition_style": ("settings", "transitions", "default_style"),
    "animation_preset": ("settings", "animations", "default_preset"),
    "broll_layout": ("settings", "broll", "default_layout"),
    "lut": ("settings", "color_and_clarity", "lut"),
    "clarity": ("settings", "color_and_clarity", "clarity"),
    "target_lufs": ("settings", "audio", "target_lufs"),
    "music_gap_db": ("settings", "audio", "music_gap_db"),
    "duck_preset": ("settings", "audio", "duck_preset"),
    "sfx_enabled": ("settings", "audio", "sfx_enabled"),
    "pacing": ("settings", "pacing_and_export", "pacing"),
    "resolution": ("settings", "pacing_and_export", "resolution"),
    "endcard_sec": ("settings", "pacing_and_export", "endcard_sec"),
    "bilingual_mode": ("settings", "captions", "bilingual_mode"),
}


def _get_nested(data: dict[str, Any], path: tuple[str, ...]) -> Any:
    cur: Any = data
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _set_nested(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    cur: Any = data
    for key in path[:-1]:
        if key not in cur or not isinstance(cur[key], dict):
            cur[key] = {}
        cur = cur[key]
    cur[path[-1]] = value


def taste_path(client: str, base_dir: Path | None = None) -> Path:
    root = base_dir if base_dir is not None else (CLIENTS_DIR / safe_slug(client))
    return root / "taste_memory.json"


def load_taste(client: str, base_dir: Path | None = None) -> dict[str, Any]:
    p = taste_path(client, base_dir=base_dir)
    if not p.exists():
        return {"client": client, "approved_plans": 0, "preferences": {}, "counts": {}, "history": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {"client": client, "approved_plans": 0, "preferences": {}, "counts": {}, "history": []}
    except Exception:
        return {"client": client, "approved_plans": 0, "preferences": {}, "counts": {}, "history": []}


def diff_plans(draft: dict[str, Any], approved: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return `{field: {"from": old, "to": new}}` for every setting changed between draft and approved."""
    changes: dict[str, dict[str, Any]] = {}
    for field, path in TRACKED_FIELDS.items():
        old = _get_nested(draft, path)
        new = _get_nested(approved, path)
        if new is not None and old != new:
            changes[field] = {"from": old, "to": new}
    return changes


def record_taste_from_diff(
    client: str,
    draft: dict[str, Any],
    approved: dict[str, Any],
    *,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Persist explicit user overrides discovered by diffing draft vs. approved plan."""
    changes = diff_plans(draft, approved)
    data = load_taste(client, base_dir=base_dir)
    data["client"] = client
    data["approved_plans"] = int(data.get("approved_plans") or 0) + 1
    prefs = data.setdefault("preferences", {})
    counts = data.setdefault("counts", {})
    now = time.strftime("%Y-%m-%d %H:%M")

    for field, delta in changes.items():
        val = delta["to"]
        prefs[field] = val
        key = f"{field}={json.dumps(val)}"
        counts[key] = int(counts.get(key) or 0) + 1

    # Always remember explicit "no flash transitions" taste
    if changes.get("transition_style", {}).get("to") in ("dissolve", "luma_fade", "hard_cut", "none"):
        prefs["avoid_flash_transitions"] = True

    data["updated_at"] = now
    data.setdefault("history", []).append({
        "at": now,
        "plan_title": str(approved.get("title") or ""),
        "changes": changes,
    })
    data["history"] = data["history"][-30:]

    p = taste_path(client, base_dir=base_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"path": str(p.resolve()), "changes": changes, "approved_plans": data["approved_plans"], "preferences": prefs}


def get_learned_overrides(
    client: str,
    *,
    explicit_fields: set[str] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Return learned preferences that are NOT overridden by explicit CLI flags."""
    explicit = explicit_fields or set()
    data = load_taste(client, base_dir=base_dir)
    prefs = data.get("preferences") or {}
    return {k: v for k, v in prefs.items() if k in TRACKED_FIELDS and k not in explicit}


def reset_taste(client: str, base_dir: Path | None = None) -> bool:
    p = taste_path(client, base_dir=base_dir)
    if p.exists():
        p.unlink()
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Taste Memory (learn from approved plan diffs).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_show = sub.add_parser("show", help="Show learned taste preferences for a client")
    p_show.add_argument("--client", required=True)

    p_diff = sub.add_parser("diff", help="Diff draft vs. approved plan and save learned taste")
    p_diff.add_argument("--draft", required=True)
    p_diff.add_argument("--approved", required=True)
    p_diff.add_argument("--client", default="")

    p_reset = sub.add_parser("reset", help="Clear learned taste memory for a client")
    p_reset.add_argument("--client", required=True)

    args = ap.parse_args()
    if args.cmd == "show":
        print(json.dumps(load_taste(args.client), indent=2, ensure_ascii=False))
    elif args.cmd == "diff":
        draft = json.loads(Path(args.draft).read_text(encoding="utf-8-sig"))
        approved = json.loads(Path(args.approved).read_text(encoding="utf-8-sig"))
        client = args.client or str(approved.get("client") or "default_client")
        res = record_taste_from_diff(client, draft, approved)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "reset":
        ok = reset_taste(args.client)
        print(f"TASTE_RESET: {'cleared' if ok else 'none found'} ({args.client})")


if __name__ == "__main__":
    main()
