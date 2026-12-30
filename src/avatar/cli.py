#!/usr/bin/env python3
"""
Open Video Studio — Cloud GPU Avatar CLI (`python ovs.py avatar ...`).

Commands:
  python ovs.py avatar pack --client <slug>
  python ovs.py avatar direct --client <slug> --episode <ep> --script <file.txt>
  python ovs.py avatar notebook --client <slug> --episode <ep> --script <file.txt> --platform kaggle|colab|both
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "avatar"))

from paths import CLIENTS_DIR, safe_slug  # noqa: E402
import notebook_builder  # noqa: E402
import script_director  # noqa: E402


def _avatar_dir(client: str) -> Path:
    d = CLIENTS_DIR / safe_slug(client) / "assets" / "avatar"
    for sub in ("photos", "voice", "generated", "notebooks"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def cmd_pack(client: str) -> int:
    ad = _avatar_dir(client)
    photos = sorted(p.name for p in (ad / "photos").glob("*") if p.is_file())
    voices = sorted(p.name for p in (ad / "voice").glob("*") if p.is_file())
    nbs = sorted(p.name for p in (ad / "notebooks").glob("*.ipynb") if p.is_file())
    print(json.dumps({
        "client": safe_slug(client),
        "avatar_dir": str(ad),
        "photos_count": len(photos),
        "photos": photos,
        "voice_count": len(voices),
        "voice": voices,
        "notebooks": nbs,
        "local_models_required": False,
    }, indent=2))
    return 0


def build_avatar_bundle(client: str, episode: str, script_text: str, platform: str = "both") -> dict:
    ad = _avatar_dir(client)
    ep = safe_slug(episode, "episode_01")
    out_dir = ad / "notebooks" / ep
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "avatar_script.txt").write_text(script_text, encoding="utf-8")

    timeline = script_director.direct_script(script_text, safe_slug(client), ep)
    saved = script_director.save_timeline(timeline, out_dir)
    notebooks = {}
    plats = ("kaggle", "colab") if platform == "both" else (platform,)
    for pl in plats:
        nb_path = out_dir / f"ovs_avatar_{ep}_{pl}.ipynb"
        notebook_builder.save_notebook(timeline, nb_path, platform=pl)
        notebooks[pl] = str(nb_path)
    return {"timeline": timeline, "saved": saved, "notebooks": notebooks}


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio — Cloud GPU Avatar Pipeline (Kaggle / Colab)")
    sub = ap.add_subparsers(dest="action", required=True)

    p_pack = sub.add_parser("pack", help="Check avatar photos, voice samples & notebooks")
    p_pack.add_argument("--client", required=True)

    p_dir = sub.add_parser("direct", help="Direct script into emotion/hand/body/pause timeline")
    p_dir.add_argument("--client", required=True)
    p_dir.add_argument("--episode", default="episode_01")
    p_dir.add_argument("--script", required=True)

    p_nb = sub.add_parser("notebook", help="Generate free Kaggle / Google Colab T4 notebook")
    p_nb.add_argument("--client", required=True)
    p_nb.add_argument("--episode", default="episode_01")
    p_nb.add_argument("--script", required=True)
    p_nb.add_argument("--platform", choices=("kaggle", "colab", "both"), default="both")

    args = ap.parse_args()
    if args.action == "pack":
        sys.exit(cmd_pack(args.client))

    sp = Path(args.script)
    script_text = sp.read_text(encoding="utf-8-sig") if sp.exists() else str(args.script)
    res = build_avatar_bundle(
        args.client,
        args.episode,
        script_text,
        platform=getattr(args, "platform", "both"),
    )
    print(json.dumps({
        "ok": True,
        "scenes": res["timeline"]["scene_count"],
        "duration_s": res["timeline"]["total_duration_s"],
        "saved": res["saved"],
        "notebooks": res["notebooks"],
    }, indent=2))


if __name__ == "__main__":
    main()
