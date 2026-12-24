"""
Universal 2026 kinetic per-word HyperFrames caption generator (zero AI tokens).
Reads any faster-whisper transcript.json and outputs a ready-to-mount
compositions/captions-kinetic.html with:
  - Punchy 2–4 word bursts
  - Dual-weight oversized power words with animated accent underline sweeps
  - Automatic face-safe placement via optional --safe-y
  - Clean GSAP timeline registration compatible with HyperFrames render contract

Usage:
  python scripts/captions_builder.py --transcript transcript.json --out captions-kinetic.html \
      --accent "#f5c96a" --accent2 "#ff6b6b" --keywords "bearing,energy,smooth,quality,free"
"""
import argparse
import html
import json
import os
import re

STOP_WORDS = {
    "a","an","the","to","of","in","on","at","for","with","and","or","but","is","are","was",
    "were","be","by","as","it","its","this","that","these","those","if","so","we","you","your",
    "i","my","our","from","into","do","did","does","would","could","should","will","can","have","has",
}


def clean_word(w):
    return re.sub(r"[^\w'-]", "", w).lower()


def chunk_words(words, max_words=4, gap_split=0.28):
    groups = []
    cur = []
    for w in words:
        txt = (w.get("word") or "").strip()
        if not txt:
            continue
        if cur:
            gap = float(w["start"]) - float(cur[-1]["end"])
            prev_end = cur[-1]["text"].endswith((".", "?", "!"))
            if len(cur) >= max_words or gap >= gap_split or prev_end:
                groups.append(cur)
                cur = []
        cur.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})
    if cur:
        groups.append(cur)
    return groups


def build_html(transcript_path, out_html, comp_id="captions-kinetic", accent="#f5c96a", accent2="#ff6b6b", keywords=None, safe_y=1380):
    with open(transcript_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    words = []
    for seg in data.get("segments", []):
        words.extend(seg.get("words", []))
    if not words:
        raise ValueError("transcript.json contains no word-level timestamps")

    kw_set = {k.strip().lower() for k in (keywords or []) if k.strip()}
    groups = chunk_words(words, max_words=4)

    divs = []
    seq_js = []
    for gi, grp in enumerate(groups, 1):
        gs = max(0.08, grp[0]["start"])
        ge = max(gs + 0.35, grp[-1]["end"] + 0.14)
        spans = []
        w_meta = []
        for wi, w in enumerate(grp):
            wid = f"kw_{gi}_{wi}"
            bid = f"kb_{gi}_{wi}"
            cw = clean_word(w["text"])
            is_key = (cw in kw_set) or (len(cw) >= 7 and cw not in STOP_WORDS and wi == len(grp) - 1)
            safe_txt = html.escape(w["text"])
            if is_key:
                cls = "w key" if (gi % 3 != 0) else "w key-alt"
                spans.append(f'<span id="{wid}" class="{cls}">{safe_txt}<span id="{bid}" class="w-bar"></span></span>')
                w_meta.append([f"#{wid}", round(max(gs, w["start"]), 3), f"#{bid}"])
            else:
                spans.append(f'<span id="{wid}" class="w">{safe_txt}</span>')
                w_meta.append([f"#{wid}", round(max(gs, w["start"]), 3)])
        divs.append(f'    <div id="kg_{gi}" class="cap-group">{"".join(spans)}</div>')
        seq_js.append([f"#kg_{gi}", round(gs, 3), round(ge, 3), w_meta])

    doc = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; pointer-events: none; overflow: visible; }}
    .cap-group {{
      position: absolute; left: 0; right: 0; top: {int(safe_y)}px; margin: 0 auto;
      width: fit-content; max-width: 920px; padding: 12px 26px 15px;
      display: flex; flex-wrap: wrap; justify-content: center; align-items: baseline;
      gap: 6px 14px; text-align: center; border-radius: 14px;
      background: rgba(14, 18, 24, 0.70);
      opacity: 0; visibility: hidden; overflow: visible;
    }}
    .w {{
      position: relative; display: inline-block;
      font-family: "Inter", sans-serif; font-weight: 600; font-size: 44px;
      line-height: 1.08; letter-spacing: -0.025em; color: rgba(248, 250, 252, 0.90);
    }}
    .w.key {{ font-weight: 900; font-size: 54px; letter-spacing: -0.03em; text-transform: uppercase; color: {accent}; }}
    .w.key-alt {{ font-weight: 900; font-size: 54px; letter-spacing: -0.03em; text-transform: uppercase; color: {accent2}; }}
    .w-bar {{
      position: absolute; left: 0; right: 0; bottom: -5px; height: 4px;
      border-radius: 2px; background: {accent}; transform-origin: left center;
    }}
    .key-alt .w-bar {{ background: {accent2}; }}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="1080" data-height="1920">
{chr(10).join(divs)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const seq = {json.dumps(seq_js)};
    for (const [grp, s, e, words] of seq) {{
      tl.set(grp, {{ visibility: "visible", opacity: 0, y: 12 }}, s);
      tl.to(grp, {{ opacity: 1, y: 0, duration: 0.16, ease: "power4.out" }}, s);
      for (const [ws, wt, bar] of words) {{
        tl.fromTo(ws, {{ opacity: 0.48, y: 12, scale: 0.94 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.18, ease: "power4.out" }}, wt);
        if (bar) tl.fromTo(bar, {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.26, ease: "power3.out" }}, wt + 0.04);
      }}
      tl.to(grp, {{ opacity: 0, y: -8, duration: 0.13, ease: "power2.in" }}, Math.max(s + 0.18, e - 0.13));
      tl.set(grp, {{ opacity: 0, visibility: "hidden" }}, e);
    }}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{comp_id}"] = tl;
  </script>
</template>
"""
    os.makedirs(os.path.dirname(out_html) or ".", exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"CAPTIONS_HTML_OK: {len(groups)} kinetic groups -> {out_html}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--comp-id", default="captions-kinetic")
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--accent2", default="#ff6b6b")
    ap.add_argument("--keywords", default="")
    ap.add_argument("--safe-y", type=int, default=1380)
    args = ap.parse_args()
    kws = [k for k in args.keywords.split(",") if k.strip()]
    build_html(args.transcript, args.out, args.comp_id, args.accent, args.accent2, kws, args.safe_y)


if __name__ == "__main__":
    main()
