#!/usr/bin/env python3
"""
Reusable 4K On-Screen Motion Elements Builder (zero AI tokens, 100% local, universal).
Generates brand-matched, transparent-overlay HyperFrames HTML elements for ANY business/product
— zero hardcoded client names, zero fabricated claims!

12 Elements:
  callout_pin | chapter_pill | progress_bar | lower_third_editorial | spec_strip
  stat_counter | before_after_slider | step_tracker | quote_pull | trust_row
  logo_bug | price_anchor

Usage:
  python ovs.py element --type chapter_pill --index 01 --title "OVERVIEW" --out el.html --res 4k
  python ovs.py element --type stat_counter --value 98 --suffix "%" --label "VERIFIED SCORE" --out stat.html
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path

ELEMENTS = [
    "callout_pin", "chapter_pill", "progress_bar", "lower_third_editorial", "spec_strip",
    "stat_counter", "before_after_slider", "step_tracker", "quote_pull", "trust_row",
    "logo_bug", "price_anchor",
]
RES_MAP = {
    ("1080p", "9:16"): (1080, 1920), ("1080p", "16:9"): (1920, 1080), ("1080p", "1:1"): (1080, 1080),
    ("4k", "9:16"): (2160, 3840), ("4k", "16:9"): (3840, 2160), ("4k", "1:1"): (2160, 2160),
}


def build_element(el_type: str, out_html: Path, opts: dict) -> Path:
    if el_type not in ELEMENTS:
        raise ValueError(f"Unknown element '{el_type}'. Choices: {', '.join(ELEMENTS)}")
    w, h = RES_MAP.get((opts.get("res", "4k"), opts.get("aspect", "9:16")), (2160, 3840))
    sc = min(w, h) / 1080.0
    acc = opts.get("accent", "#f5c96a")
    dur = float(opts.get("duration", 4.0))
    title = html.escape(str(opts.get("title", "")))
    sub = html.escape(str(opts.get("subtitle", "")))
    label = html.escape(str(opts.get("label", title)))
    cid = f"el-{el_type.replace('_', '-')}"
    items = [x.strip() for x in str(opts.get("items", "")).split(",") if x.strip()]

    body_css = ""
    body_html = ""
    anim_js = ""

    if el_type == "chapter_pill":
        idx = html.escape(str(opts.get("index", "01")))
        body_css = f".pill{{position:absolute;left:{int(56*sc)}px;top:{int(76*sc)}px;display:flex;align-items:center;gap:{int(14*sc)}px;padding:{int(10*sc)}px {int(22*sc)}px;border-left:{max(3,int(5*sc))}px solid {acc};background:rgba(10,13,18,0.62);color:#fff;font-family:Inter,sans-serif;font-weight:700;font-size:{int(28*sc)}px;letter-spacing:.16em;text-transform:uppercase;}}"
        body_html = f'<div id="el" class="pill"><span style="color:{acc}">{idx}</span><span>{title or "CHAPTER"}</span></div>'
        anim_js = f'tl.fromTo("#el",{{opacity:0,x:-{int(28*sc)}}},{{opacity:1,x:0,duration:0.45,ease:"power3.out"}},0.1);tl.to("#el",{{opacity:0,duration:0.3}},{max(0.6,dur-0.35):.2f});'
    elif el_type == "lower_third_editorial":
        body_css = f".lt{{position:absolute;left:{int(56*sc)}px;bottom:{int(220*sc)}px;border-left:{max(4,int(6*sc))}px solid {acc};padding:{int(6*sc)}px 0 {int(6*sc)}px {int(22*sc)}px;font-family:Inter,sans-serif;text-shadow:0 3px 16px rgba(0,0,0,0.85);}}.lt-t{{color:#fff;font-weight:800;font-size:{int(48*sc)}px;line-height:1.05;}}.lt-s{{color:{acc};font-weight:600;font-size:{int(26*sc)}px;letter-spacing:.1em;text-transform:uppercase;margin-top:{int(6*sc)}px;}}"
        body_html = f'<div id="el" class="lt"><div class="lt-t">{title or "SPEAKER NAME"}</div><div class="lt-s">{sub}</div></div>'
        anim_js = f'tl.fromTo("#el",{{opacity:0,x:-{int(32*sc)}}},{{opacity:1,x:0,duration:0.5,ease:"power3.out"}},0.15);tl.to("#el",{{opacity:0,x:-{int(18*sc)},duration:0.3}},{max(0.8,dur-0.35):.2f});'
    elif el_type == "callout_pin":
        px = int(float(opts.get("x", 50)) * w / 100.0)
        py = int(float(opts.get("y", 48)) * h / 100.0)
        body_css = f".pin-dot{{position:absolute;left:{px-int(14*sc)}px;top:{py-int(14*sc)}px;width:{int(28*sc)}px;height:{int(28*sc)}px;border-radius:50%;border:{max(3,int(4*sc))}px solid {acc};box-shadow:0 0 0 {int(8*sc)}px rgba(0,0,0,0.35);}}.pin-line{{position:absolute;left:{px+int(16*sc)}px;top:{py-int(2*sc)}px;width:{int(130*sc)}px;height:{max(2,int(3*sc))}px;background:{acc};transform-origin:left center;}}.pin-lbl{{position:absolute;left:{px+int(156*sc)}px;top:{py-int(22*sc)}px;color:#fff;font-family:Inter,sans-serif;font-weight:800;font-size:{int(30*sc)}px;letter-spacing:.06em;text-transform:uppercase;text-shadow:0 3px 14px rgba(0,0,0,0.9);}}"
        body_html = f'<div id="p1" class="pin-dot"></div><div id="p2" class="pin-line"></div><div id="p3" class="pin-lbl">{label or "DETAIL"}</div>'
        anim_js = 'tl.fromTo("#p1",{scale:0,opacity:0},{scale:1,opacity:1,duration:0.3,ease:"back.out(1.8)"},0.1);tl.fromTo("#p2",{scaleX:0},{scaleX:1,duration:0.35,ease:"power3.out"},0.25);tl.fromTo("#p3",{opacity:0,x:-12},{opacity:1,x:0,duration:0.3},0.4);'
    elif el_type == "progress_bar":
        body_css = f".pb-bg{{position:absolute;left:0;right:0;top:0;height:{max(6,int(8*sc))}px;background:rgba(255,255,255,0.16);}}.pb-fg{{width:100%;height:100%;background:{acc};transform-origin:left center;}}"
        body_html = '<div class="pb-bg"><div id="el" class="pb-fg"></div></div>'
        anim_js = f'tl.fromTo("#el",{{scaleX:0}},{{scaleX:1,duration:{dur:.2f},ease:"none"}},0);'
    elif el_type == "stat_counter":
        val = float(opts.get("value", 0))
        sfx = html.escape(str(opts.get("suffix", "")))
        body_css = f".st{{position:absolute;left:50%;top:42%;transform:translate(-50%,-50%);text-align:center;font-family:Inter,sans-serif;text-shadow:0 6px 26px rgba(0,0,0,0.85);}}.st-n{{color:{acc};font-weight:900;font-size:{int(132*sc)}px;line-height:1;}}.st-l{{color:#f8fafc;font-weight:700;font-size:{int(34*sc)}px;letter-spacing:.18em;text-transform:uppercase;margin-top:{int(12*sc)}px;}}"
        body_html = f'<div class="st"><div id="num" class="st-n">0{sfx}</div><div class="st-l">{label}</div></div>'
        anim_js = f'const o={{v:0}};tl.to(o,{{v:{val},duration:{min(1.6,dur*0.55):.2f},ease:"power2.out",onUpdate:()=>{{document.getElementById("num").textContent=Math.round(o.v)+"{sfx}";}}}},0.1);'
    elif el_type == "spec_strip":
        chips = "".join(f'<div class="sc-item"><span>{html.escape(it)}</span></div>' for it in (items or ["SPEC A", "SPEC B"]))
        body_css = f".ss{{position:absolute;left:50%;bottom:{int(180*sc)}px;transform:translateX(-50%);display:flex;gap:{int(16*sc)}px;}}.sc-item{{padding:{int(12*sc)}px {int(22*sc)}px;border-top:{max(3,int(4*sc))}px solid {acc};background:rgba(10,13,18,0.68);color:#f8fafc;font-family:IBM Plex Mono,Consolas,monospace;font-weight:600;font-size:{int(26*sc)}px;white-space:nowrap;}}"
        body_html = f'<div id="el" class="ss">{chips}</div>'
        anim_js = 'tl.fromTo("#el",{opacity:0,y:24},{opacity:1,y:0,duration:0.45,ease:"power3.out"},0.15);'
    elif el_type == "before_after_slider":
        bef = html.escape(str(opts.get("before", "")))
        aft = html.escape(str(opts.get("after", "")))
        body_css = f".ba{{position:absolute;inset:0;overflow:hidden;}}.ba img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;}}.ba-bar{{position:absolute;top:0;bottom:0;left:50%;width:{max(4,int(6*sc))}px;background:{acc};}}"
        body_html = f'<div class="ba"><img src="{bef}" alt=""/><img id="aft" src="{aft}" alt="" style="clip-path:inset(0 50% 0 0)"/><div id="bar" class="ba-bar"></div></div>'
        anim_js = f'tl.fromTo("#aft",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:{max(1.2,dur*0.65):.2f},ease:"power2.inOut"}},0.3);tl.fromTo("#bar",{{left:"0%"}},{{left:"100%",duration:{max(1.2,dur*0.65):.2f},ease:"power2.inOut"}},0.3);'
    elif el_type == "step_tracker":
        active = int(opts.get("active", 1))
        st_list = items or ["Step 1", "Step 2", "Step 3"]
        segs = "".join(f'<div class="sp {"act" if i==active else ""}">{i}. {html.escape(s)}</div>' for i, s in enumerate(st_list, 1))
        body_css = f".st-bar{{position:absolute;left:50%;top:{int(74*sc)}px;transform:translateX(-50%);display:flex;gap:{int(14*sc)}px;font-family:Inter,sans-serif;}}.sp{{padding:{int(9*sc)}px {int(18*sc)}px;background:rgba(10,13,18,0.58);color:#94a3b8;font-size:{int(24*sc)}px;font-weight:700;}}.sp.act{{background:{acc};color:#0c0f14;}}"
        body_html = f'<div id="el" class="st-bar">{segs}</div>'
        anim_js = 'tl.fromTo("#el",{opacity:0,y:-16},{opacity:1,y:0,duration:0.4,ease:"power3.out"},0.1);'
    elif el_type == "quote_pull":
        author = html.escape(str(opts.get("author", "")))
        body_css = f".qp{{position:absolute;left:{int(90*sc)}px;right:{int(90*sc)}px;top:40%;font-family:Georgia,serif;color:#f8fafc;text-shadow:0 4px 20px rgba(0,0,0,0.9);}}.qp-t{{font-size:{int(56*sc)}px;line-height:1.25;font-style:italic;}}.qp-a{{font-family:Inter,sans-serif;font-size:{int(28*sc)}px;color:{acc};letter-spacing:.14em;text-transform:uppercase;margin-top:{int(20*sc)}px;}}"
        body_html = f'<div id="el" class="qp"><div class="qp-t">&ldquo;{title or label}&rdquo;</div><div class="qp-a">&mdash; {author}</div></div>'
        anim_js = 'tl.fromTo("#el",{opacity:0,y:20},{opacity:1,y:0,duration:0.55,ease:"power3.out"},0.15);'
    elif el_type == "trust_row":
        badges = "".join(f'<div class="tr-b">{html.escape(it)}</div>' for it in (items or ["FACT 1", "FACT 2"]))
        body_css = f".tr{{position:absolute;left:50%;bottom:{int(190*sc)}px;transform:translateX(-50%);display:flex;gap:{int(18*sc)}px;}}.tr-b{{padding:{int(10*sc)}px {int(20*sc)}px;border:{max(2,int(2*sc))}px solid {acc};background:rgba(10,13,18,0.60);color:#fff;font-family:Inter,sans-serif;font-weight:700;font-size:{int(24*sc)}px;letter-spacing:.08em;text-transform:uppercase;}}"
        body_html = f'<div id="el" class="tr">{badges}</div>'
        anim_js = 'tl.fromTo("#el",{opacity:0,y:16},{opacity:1,y:0,duration:0.45,ease:"power3.out"},0.15);'
    elif el_type == "logo_bug":
        logo = html.escape(str(opts.get("logo", "")))
        corner = opts.get("corner", "tr")
        pos = "top:56px;right:56px;" if corner == "tr" else ("top:56px;left:56px;" if corner == "tl" else ("bottom:56px;right:56px;" if corner == "br" else "bottom:56px;left:56px;"))
        body_css = f".lb{{position:absolute;{pos}max-width:{int(180*sc)}px;opacity:0.82;filter:drop-shadow(0 2px 10px rgba(0,0,0,0.6));}}"
        body_html = f'<img id="el" class="lb" src="{logo}" alt="Logo"/>'
        anim_js = 'tl.fromTo("#el",{opacity:0},{opacity:0.82,duration:0.4},0.1);'
    elif el_type == "price_anchor":
        price = html.escape(str(opts.get("price", "")))
        note = html.escape(str(opts.get("note", "")))
        body_css = f".pa{{position:absolute;left:50%;bottom:{int(220*sc)}px;transform:translateX(-50%);text-align:center;padding:{int(22*sc)}px {int(42*sc)}px;background:rgba(10,13,18,0.78);border-top:{max(4,int(6*sc))}px solid {acc};font-family:Inter,sans-serif;}}.pa-p{{color:{acc};font-weight:900;font-size:{int(74*sc)}px;line-height:1;}}.pa-n{{color:#e2e8f0;font-weight:600;font-size:{int(26*sc)}px;margin-top:{int(8*sc)}px;}}"
        body_html = f'<div id="el" class="pa"><div class="pa-p">{price}</div><div class="pa-n">{note}</div></div>'
        anim_js = 'tl.fromTo("#el",{opacity:0,scale:0.94,y:16},{opacity:1,scale:1,y:0,duration:0.45,ease:"power3.out"},0.15);'

    doc = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; pointer-events: none; }}
    {body_css}
  </style>
  <div id="root" data-composition-id="{cid}" data-width="{w}" data-height="{h}">
    {body_html}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    {anim_js}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    print(f"ELEMENT_OK ({el_type}, {w}x{h}): {out_html}")
    return out_html


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate reusable 4K brand-matched HyperFrames elements.")
    ap.add_argument("--type", required=True, choices=ELEMENTS)
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", default="4k", choices=["1080p", "4k"])
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--duration", type=float, default=4.0)
    ap.add_argument("--title", default="")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--index", default="01")
    ap.add_argument("--items", default="")
    ap.add_argument("--value", default="0")
    ap.add_argument("--suffix", default="")
    ap.add_argument("--author", default="")
    ap.add_argument("--logo", default="")
    ap.add_argument("--corner", default="tr", choices=["tl", "tr", "bl", "br"])
    ap.add_argument("--price", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--before", default="")
    ap.add_argument("--after", default="")
    ap.add_argument("--active", type=int, default=1)
    ap.add_argument("--x", type=float, default=50.0)
    ap.add_argument("--y", type=float, default=48.0)
    args = ap.parse_args()
    build_element(args.type, Path(args.out), vars(args))


if __name__ == "__main__":
    main()
