#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Offline Single-File Storyboard Review Export (`STORYBOARD_REVIEW.html`).

ZERO web server, ZERO running port, ZERO browser UI backend!
Produces a portable, self-contained HTML review sheet that any client can open
double-clicking locally (even offline), showing:
  - Plan specs, Human-Realism Score, Hook Score, Finishing QC status
  - Shot-by-shot Storyboard cards with embedded base64 frame previews (when available)
  - Visual safe-zone, focus anchor, caption style/type, camera, B-roll, TX & SFX badges
  - Simple client note boxes with a 1-click "Copy Revision Commands" generator
    mapping directly to `python ovs.py revise --plan ... --note "..."`!

Usage:
  python ovs.py review-html --plan <pre_edit_plan.json> [--out STORYBOARD_REVIEW.html]
"""
from __future__ import annotations

import argparse
import base64
import html
import json
from pathlib import Path
from typing import Any


def _img_data_uri(path_str: str) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    if not p.exists() or not p.is_file():
        return ""
    if p.stat().st_size > 1_200_000:
        return ""
    ext = p.suffix.lower().lstrip(".")
    mime = "jpeg" if ext in ("jpg", "jpeg") else (ext if ext in ("png", "webp") else "jpeg")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{b64}"


def build_review_html(plan: dict[str, Any], out_html: Path) -> Path:
    und = plan.get("understanding") or {}
    st = plan.get("settings") or {}
    hr = plan.get("human_realism") or {}
    ret = plan.get("retention") or {}
    fqc = plan.get("finishing_qc") or {}
    sb = plan.get("storyboard") or []
    accent = str((st.get("captions") or {}).get("accent_hex") or "#e8d2a6")
    plan_json_path = str((plan.get("artifacts") or {}).get("plan_json") or "pre_edit_plan.json")

    cards: list[str] = []
    for b in sb:
        sf = b.get("storyboard_frame") or {}
        img_uri = _img_data_uri(str(sf.get("frame_image") or ""))
        thumb = (
            f'<img class="thumb" src="{img_uri}" alt="{html.escape(b["id"])}" />'
            if img_uri
            else f'<div class="thumb-empty">{html.escape(b["id"])} · {html.escape(sf.get("shot_size", "MS"))}</div>'
        )
        br = b.get("broll") or {}
        b_txt = br.get("asset_name") or (f"suggest: {br.get('search_query_suggestion')}" if br.get("search_query_suggestion") else "A-roll only")
        cap = b.get("captions") or {}
        cam = b.get("camera") or {}
        tx = b.get("transition_in") or {}
        cards.append(f"""
        <article class="card" data-beat="{html.escape(b['id'])}" data-start="{b['start']:.1f}">
          {thumb}
          <div class="meta">
            <div class="row-top">
              <span class="badge">{html.escape(b['id'])} · {html.escape(str(b.get('role', '')).upper())}</span>
              <span class="tc">{b['start']:.1f}s – {b['end']:.1f}s</span>
            </div>
            <h3>{html.escape(str(b.get('title') or ''))}</h3>
            <p class="spoken">{html.escape(str(b.get('spoken_text') or '(visual beat)'))}</p>
            <div class="chips">
              <span>CAP: {html.escape(str(cap.get('style')))} / {html.escape(str(cap.get('type')))}</span>
              <span>CAM: {html.escape(str(cam.get('style')))}</span>
              <span>TX: {html.escape(str(tx.get('xfade')))}</span>
              <span>B-ROLL: {html.escape(str(b_txt))}</span>
            </div>
            <label class="note-lbl">Client note for {html.escape(b['id'])}:</label>
            <input class="note-input" type="text" placeholder="e.g. calm the zoom, use dissolve, swap broll..." />
          </div>
        </article>""")

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Storyboard Review — {html.escape(str(plan.get('title') or 'Video Plan'))}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif; background: #0c1018; color: #eef2f7; padding: 28px; }}
    .wrap {{ max-width: 1180px; margin: 0 auto; }}
    header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; padding-bottom: 20px; border-bottom: 1px solid #222b3a; }}
    h1 {{ margin: 0; font-size: 22px; }}
    .sub {{ color: #9aa7ba; font-size: 13px; margin-top: 4px; }}
    .kpis {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .kpi {{ background: #151c29; border: 1px solid #263144; border-radius: 10px; padding: 8px 14px; font-size: 12px; }}
    .kpi b {{ color: {html.escape(accent)}; font-size: 14px; display: block; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; margin-top: 22px; }}
    .card {{ background: #131925; border: 1px solid #232d3f; border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; }}
    .thumb {{ width: 100%; height: 190px; object-fit: cover; display: block; background: #0a0e14; }}
    .thumb-empty {{ width: 100%; height: 140px; background: linear-gradient(135deg, #182132, #0f1520); display: flex; align-items: center; justify-content: center; color: #9aa7ba; font-weight: 700; font-size: 14px; }}
    .meta {{ padding: 14px; display: flex; flex-direction: column; gap: 8px; flex: 1; }}
    .row-top {{ display: flex; justify-content: space-between; align-items: center; font-size: 12px; }}
    .badge {{ background: rgba(255,255,255,0.08); color: {html.escape(accent)}; padding: 3px 8px; border-radius: 6px; font-weight: 700; }}
    .tc {{ color: #9aa7ba; }}
    h3 {{ margin: 0; font-size: 15px; }}
    .spoken {{ margin: 0; font-size: 13px; color: #c5d0de; line-height: 1.4; }}
    .chips {{ display: flex; flex-wrap: wrap; gap: 6px; font-size: 11px; }}
    .chips span {{ background: #1b2434; border: 1px solid #2b374d; padding: 3px 7px; border-radius: 6px; color: #d5dfec; }}
    .note-lbl {{ font-size: 11px; color: #9aa7ba; margin-top: 4px; }}
    .note-input {{ width: 100%; background: #0d121b; border: 1px solid #2d384d; border-radius: 8px; padding: 8px 10px; color: #eef2f7; font-size: 12px; }}
    .export {{ margin-top: 24px; background: #131925; border: 1px solid #232d3f; border-radius: 12px; padding: 16px; }}
    button {{ background: {html.escape(accent)}; color: #0c1018; border: 0; border-radius: 8px; padding: 9px 16px; font-weight: 700; cursor: pointer; }}
    pre {{ background: #0a0e14; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; color: #cce3ff; margin: 10px 0 0; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>{html.escape(str(plan.get('title') or 'Storyboard Review'))}</h1>
        <div class="sub">{html.escape(str(und.get('filename') or ''))} · {html.escape(str(und.get('aspect') or '9:16'))} · {und.get('duration_sec', 0)}s · Status: {html.escape(str(plan.get('status', 'draft')).upper())}</div>
      </div>
      <div class="kpis">
        <div class="kpi">Human Realism<b>{hr.get('human_realism_score', '-')}/100</b></div>
        <div class="kpi">Hook Score<b>{ret.get('hook_score', '-')}/100</b></div>
        <div class="kpi">Finishing QC<b>{html.escape(str(fqc.get('overall', 'pass')).upper())}</b></div>
      </div>
    </header>
    <section class="grid">{''.join(cards)}</section>
    <section class="export">
      <button type="button" onclick="gen()">Generate Revision Commands</button>
      <pre id="out">Add notes on any shot above and click "Generate Revision Commands".</pre>
    </section>
  </div>
  <script>
    const PLAN_PATH = {json.dumps(plan_json_path)};
    function gen() {{
      const cmds = [];
      document.querySelectorAll('.card').forEach(c => {{
        const val = c.querySelector('.note-input').value.trim();
        if (val) {{
          const beat = c.getAttribute('data-beat');
          const safe = val.replace(/"/g, "'");
          cmds.push(`python ovs.py revise --plan "${{PLAN_PATH}}" --note "${{beat}} ${{safe}}"`);
        }}
      }});
      document.getElementById('out').textContent = cmds.length ? cmds.join('\\n') : 'No notes entered yet.';
    }}
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return out_html


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Offline Single-File Storyboard Review HTML.")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    pp = Path(args.plan).resolve()
    plan = json.loads(pp.read_text(encoding="utf-8-sig"))
    out = Path(args.out).resolve() if args.out else (pp.parent / "STORYBOARD_REVIEW.html")
    res = build_review_html(plan, out)
    print(f"REVIEW_HTML_OK: {res}")


if __name__ == "__main__":
    main()
