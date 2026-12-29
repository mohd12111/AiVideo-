#!/usr/bin/env python3
"""
Open Video Studio v8.6 — Universal Quotation Maker & Pricing Engine.

100% local, zero AI tokens, product-agnostic (zero hardcoded private names).
Generates professional, print-ready A4/PDF client quotations in INR (₹) or USD ($):
  - 5 core video-editing service packages + 9 add-ons + custom line items
  - Optional GST / Tax % (e.g. 18% GST), percentage or flat discount
  - Advance / balance payment split (e.g. 50% to start, 50% before final export)
  - Non-destructive versioning (`quote_v1 -> quote_v2 -> ...`) inside
    `clients/<client>/02_auto_workspace/quotes/`
  - Outputs: `quote_v{N}.json`, printable `quote_v{N}.html`, and `quote_v{N}.md`

Usage:
  python ovs.py quote --catalog
  python ovs.py quote --client acme --package reel_pro_bespoke --qty 4 --addons multi_aspect,thumbnails --currency INR --gst 18
  python ovs.py quote --client acme --package youtube_explainer --qty 1 --currency USD --seller "My Video Studio"
"""
from __future__ import annotations

import argparse
import html
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, safe_slug  # noqa: E402

CURRENCY_SYMBOLS = {"INR": "₹", "USD": "$"}

DEFAULT_PACKAGES: list[dict[str, Any]] = [
    {
        "id": "reel_starter",
        "name": "Starter Reel / Short",
        "unit": "video",
        "desc": "Up to 60s vertical cut, clean audio, color balance, single caption style, 1 revision round.",
        "price_inr": 1500,
        "price_usd": 25,
        "turnaround_days": 2,
        "revisions": 1,
    },
    {
        "id": "reel_pro_bespoke",
        "name": "Expert Bespoke Reel (Plan-First + De-AI)",
        "unit": "video",
        "desc": "Up to 90s edit with Pre-Edit Plan, Visual Storyboard, HyperFrames SVG motion, De-AI human-realism pass, sound design & 2 revision rounds.",
        "price_inr": 4500,
        "price_usd": 75,
        "turnaround_days": 3,
        "revisions": 2,
    },
    {
        "id": "youtube_explainer",
        "name": "YouTube / Long-Form Edit (16:9)",
        "unit": "video",
        "desc": "Up to 10 min narrative cut, retake/filler cleanup, B-roll polish, chapters, SRT/VTT subtitles, 3 thumbnails & 2 revision rounds.",
        "price_inr": 9500,
        "price_usd": 160,
        "turnaround_days": 5,
        "revisions": 2,
    },
    {
        "id": "product_ad_pack",
        "name": "Converting Product Ad Pack",
        "unit": "pack",
        "desc": "9:16 + 1:1 + 16:9 deliverables, 2-3 A/B opening hook variants, grounded ad copy & QA report.",
        "price_inr": 12000,
        "price_usd": 199,
        "turnaround_days": 4,
        "revisions": 2,
    },
    {
        "id": "monthly_retainer_12",
        "name": "Monthly Growth Retainer (12 Reels)",
        "unit": "month",
        "desc": "12 bespoke Reels/month, dedicated Taste Memory, series variety planning, priority turnaround & publish packs.",
        "price_inr": 42000,
        "price_usd": 690,
        "turnaround_days": 30,
        "revisions": 2,
    },
]

DEFAULT_ADDONS: list[dict[str, Any]] = [
    {"id": "rush_24h", "name": "Rush 24-Hour Delivery", "price_inr": 2000, "price_usd": 35, "unit": "video"},
    {"id": "extra_revision", "name": "Extra Revision Round", "price_inr": 800, "price_usd": 15, "unit": "round"},
    {"id": "multi_aspect", "name": "Multi-Aspect Reframe (9:16 + 1:1 + 16:9)", "price_inr": 1500, "price_usd": 25, "unit": "video"},
    {"id": "ab_hooks", "name": "A/B Opening Hook Variants (2–3 cuts)", "price_inr": 1200, "price_usd": 20, "unit": "video"},
    {"id": "bilingual_caps", "name": "Bilingual / Hinglish Dual Subtitles", "price_inr": 1000, "price_usd": 18, "unit": "video"},
    {"id": "blender_3d", "name": "Custom Blender 3D Cutaway / Product Spin", "price_inr": 5000, "price_usd": 85, "unit": "scene"},
    {"id": "thumbnails", "name": "Thumbnail Pack (3 Face-Scored Options)", "price_inr": 900, "price_usd": 15, "unit": "pack"},
    {"id": "publish_pack", "name": "Publish Pack (SRT/VTT + Chapters + Copy)", "price_inr": 600, "price_usd": 10, "unit": "video"},
    {"id": "shoot_assembly", "name": "Multi-Clip Shoot Folder Assembly & Color Match", "price_inr": 1800, "price_usd": 30, "unit": "shoot"},
]


def get_pricing_catalog() -> dict[str, Any]:
    return {
        "currencies": ["INR", "USD"],
        "default_currency": "INR",
        "default_gst_pct": 18.0,
        "default_advance_pct": 50.0,
        "packages": DEFAULT_PACKAGES,
        "addons": DEFAULT_ADDONS,
    }


def _money(amount: float, currency: str) -> str:
    sym = CURRENCY_SYMBOLS.get(currency, "")
    val = round(float(amount), 2)
    if abs(val - round(val)) < 0.005:
        return f"{sym}{int(round(val)):,}"
    return f"{sym}{val:,.2f}"


def _next_quote_version(quotes_dir: Path) -> int:
    quotes_dir.mkdir(parents=True, exist_ok=True)
    nums: list[int] = []
    for f in quotes_dir.glob("quote_v*.json"):
        tail = f.stem.replace("quote_v", "")
        if tail.isdigit():
            nums.append(int(tail))
    return (max(nums) + 1) if nums else 1


def build_quotation(
    *,
    client_slug: str,
    client_name: str = "",
    client_contact: str = "",
    seller_name: str = "Your Video Editing Studio",
    seller_contact: str = "",
    project_title: str = "Video Editing Services",
    package_id: str = "reel_pro_bespoke",
    qty: int = 1,
    addon_ids: list[str] | None = None,
    custom_items: list[dict[str, Any]] | None = None,
    currency: str = "INR",
    discount_pct: float = 0.0,
    discount_flat: float = 0.0,
    tax_pct: float = 0.0,
    advance_pct: float = 50.0,
    valid_days: int = 14,
    notes: str = "",
    out_dir: Path | None = None,
    save: bool = True,
) -> dict[str, Any]:
    cur = currency.upper() if currency.upper() in CURRENCY_SYMBOLS else "INR"
    price_key = "price_inr" if cur == "INR" else "price_usd"
    pkg_map = {p["id"]: p for p in DEFAULT_PACKAGES}
    add_map = {a["id"]: a for a in DEFAULT_ADDONS}

    line_items: list[dict[str, Any]] = []
    pkg = pkg_map.get(package_id)
    eff_qty = max(1, int(qty))
    turnaround = 3
    revisions = 2
    if pkg:
        unit_p = float(pkg[price_key])
        turnaround = int(pkg["turnaround_days"])
        revisions = int(pkg["revisions"])
        line_items.append({
            "kind": "package",
            "id": pkg["id"],
            "name": pkg["name"],
            "desc": pkg["desc"],
            "unit": pkg["unit"],
            "qty": eff_qty,
            "unit_price": unit_p,
            "line_total": round(unit_p * eff_qty, 2),
        })

    for aid in addon_ids or []:
        ad = add_map.get(str(aid).strip())
        if not ad:
            continue
        unit_p = float(ad[price_key])
        a_qty = eff_qty if ad["unit"] == "video" and package_id != "monthly_retainer_12" else 1
        line_items.append({
            "kind": "addon",
            "id": ad["id"],
            "name": ad["name"],
            "desc": f"Add-on ({ad['unit']})",
            "unit": ad["unit"],
            "qty": a_qty,
            "unit_price": unit_p,
            "line_total": round(unit_p * a_qty, 2),
        })

    for ci in custom_items or []:
        cname = str(ci.get("name") or "").strip()
        if not cname:
            continue
        c_qty = max(1, int(ci.get("qty") or 1))
        c_price = max(0.0, float(ci.get("unit_price") or 0.0))
        line_items.append({
            "kind": "custom",
            "id": "custom",
            "name": cname,
            "desc": str(ci.get("desc") or "Custom scope"),
            "unit": str(ci.get("unit") or "item"),
            "qty": c_qty,
            "unit_price": c_price,
            "line_total": round(c_price * c_qty, 2),
        })

    if not line_items:
        raise ValueError("Quotation must include at least one package, add-on, or custom line item.")

    subtotal = round(sum(it["line_total"] for it in line_items), 2)
    disc_p = max(0.0, min(90.0, float(discount_pct)))
    disc_f = max(0.0, float(discount_flat))
    discount_amt = round(min(subtotal, subtotal * (disc_p / 100.0) + disc_f), 2)
    taxable = round(max(0.0, subtotal - discount_amt), 2)
    tax_r = max(0.0, min(40.0, float(tax_pct)))
    tax_amt = round(taxable * (tax_r / 100.0), 2)
    grand_total = round(taxable + tax_amt, 2)
    adv_r = max(0.0, min(100.0, float(advance_pct)))
    advance_amt = round(grand_total * (adv_r / 100.0), 2)
    balance_amt = round(grand_total - advance_amt, 2)

    c_slug = safe_slug(client_slug or "client")
    quotes_dir = out_dir.resolve() if out_dir else (CLIENTS_DIR / c_slug / "02_auto_workspace" / "quotes")
    ver = _next_quote_version(quotes_dir) if save else 1
    now_dt = datetime.now()
    valid_until = (now_dt + timedelta(days=max(1, int(valid_days)))).strftime("%Y-%m-%d")
    quote_id = f"QT-{c_slug.upper()[:8]}-{now_dt.strftime('%Y%m%d')}-V{ver}"

    quote: dict[str, Any] = {
        "quote_id": quote_id,
        "version": ver,
        "status": "draft",
        "created_at": now_dt.strftime("%Y-%m-%d %H:%M"),
        "valid_until": valid_until,
        "currency": cur,
        "currency_symbol": CURRENCY_SYMBOLS[cur],
        "seller": {"name": seller_name, "contact": seller_contact},
        "client": {"slug": c_slug, "name": client_name or c_slug.replace("_", " ").title(), "contact": client_contact},
        "project_title": project_title,
        "turnaround_days": turnaround,
        "included_revisions": revisions,
        "line_items": line_items,
        "totals": {
            "subtotal": subtotal,
            "discount_pct": disc_p,
            "discount_flat": disc_f,
            "discount_amount": discount_amt,
            "taxable_amount": taxable,
            "tax_pct": tax_r,
            "tax_amount": tax_amt,
            "grand_total": grand_total,
            "advance_pct": adv_r,
            "advance_amount": advance_amt,
            "balance_amount": balance_amt,
        },
        "notes": notes or "Scope includes Plan-First Storyboard approval before final render. Additional rounds billed at standard add-on rate.",
        "artifacts": {},
    }

    if save:
        quotes_dir.mkdir(parents=True, exist_ok=True)
        j_p = quotes_dir / f"quote_v{ver}.json"
        h_p = quotes_dir / f"quote_v{ver}.html"
        m_p = quotes_dir / f"quote_v{ver}.md"
        quote["artifacts"] = {
            "json": str(j_p.resolve()),
            "html": str(h_p.resolve()),
            "md": str(m_p.resolve()),
        }
        j_p.write_text(json.dumps(quote, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        h_p.write_text(render_quote_html(quote), encoding="utf-8")
        m_p.write_text(render_quote_md(quote), encoding="utf-8")
    return quote


def render_quote_md(q: dict[str, Any]) -> str:
    cur = q["currency"]
    t = q["totals"]
    lines = [
        f"# Quotation `{q['quote_id']}` — {q['project_title']}",
        f"- **From:** {q['seller']['name']}" + (f" ({q['seller']['contact']})" if q['seller']['contact'] else ""),
        f"- **To:** {q['client']['name']}" + (f" ({q['client']['contact']})" if q['client']['contact'] else ""),
        f"- **Date:** {q['created_at']} · **Valid Until:** {q['valid_until']}",
        f"- **Turnaround:** ~{q['turnaround_days']} day(s) · **Included Revisions:** {q['included_revisions']}",
        "",
        "| Item | Qty | Unit Price | Total |",
        "| --- | ---: | ---: | ---: |",
    ]
    for it in q["line_items"]:
        lines.append(f"| **{it['name']}** | {it['qty']} | {_money(it['unit_price'], cur)} | {_money(it['line_total'], cur)} |")
    lines += [
        "",
        f"- **Subtotal:** {_money(t['subtotal'], cur)}",
    ]
    if t["discount_amount"] > 0:
        lines.append(f"- **Discount:** -{_money(t['discount_amount'], cur)}")
    if t["tax_pct"] > 0:
        lines.append(f"- **Tax / GST ({t['tax_pct']:.1f}%):** {_money(t['tax_amount'], cur)}")
    lines += [
        f"- **Grand Total:** **{_money(t['grand_total'], cur)}**",
        f"- **Advance ({t['advance_pct']:.0f}%):** {_money(t['advance_amount'], cur)} · **Balance on Approval:** {_money(t['balance_amount'], cur)}",
        "",
        f"> {q['notes']}",
    ]
    return "\n".join(lines) + "\n"


def render_quote_html(q: dict[str, Any]) -> str:
    cur = q["currency"]
    t = q["totals"]
    rows = "\n".join(
        f"<tr>"
        f"<td><strong>{html.escape(it['name'])}</strong><div class='desc'>{html.escape(it.get('desc', ''))}</div></td>"
        f"<td class='num'>{it['qty']} {html.escape(it.get('unit', ''))}</td>"
        f"<td class='num'>{_money(it['unit_price'], cur)}</td>"
        f"<td class='num'><strong>{_money(it['line_total'], cur)}</strong></td>"
        f"</tr>"
        for it in q["line_items"]
    )
    disc_row = f"<tr><td>Discount</td><td class='num'>-{_money(t['discount_amount'], cur)}</td></tr>" if t["discount_amount"] > 0 else ""
    tax_row = f"<tr><td>GST / Tax ({t['tax_pct']:.1f}%)</td><td class='num'>{_money(t['tax_amount'], cur)}</td></tr>" if t["tax_pct"] > 0 else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Quotation {html.escape(q['quote_id'])}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif; background: #f3f5f8; color: #151b26; padding: 28px; }}
    .sheet {{ max-width: 820px; margin: 0 auto; background: #fff; border-radius: 14px; padding: 40px 44px; box-shadow: 0 18px 48px rgba(15,23,42,0.08); }}
    .head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; border-bottom: 2px solid #e5e9f0; padding-bottom: 20px; }}
    .brand {{ font-size: 22px; font-weight: 800; letter-spacing: -0.02em; }}
    .muted {{ color: #64748b; font-size: 13px; margin-top: 4px; }}
    .qid {{ text-align: right; }}
    .qid .tag {{ display: inline-block; background: #111827; color: #f5c96a; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 6px; }}
    .parties {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin: 22px 0; }}
    .box h4 {{ margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th, td {{ padding: 12px 10px; border-bottom: 1px solid #e5e9f0; text-align: left; vertical-align: top; font-size: 14px; }}
    th {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.07em; color: #64748b; background: #f8fafc; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .desc {{ color: #64748b; font-size: 12px; margin-top: 3px; }}
    .totals {{ width: 320px; margin-left: auto; margin-top: 20px; border-collapse: collapse; }}
    .totals td {{ padding: 7px 6px; border-bottom: 1px solid #eef2f7; font-size: 14px; }}
    .totals .grand td {{ font-size: 18px; font-weight: 800; border-top: 2px solid #111827; border-bottom: 0; padding-top: 12px; }}
    .pay-split {{ display: flex; gap: 16px; margin-top: 20px; }}
    .pill {{ flex: 1; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px 16px; }}
    .pill span {{ display: block; font-size: 11px; text-transform: uppercase; color: #64748b; letter-spacing: 0.06em; }}
    .pill strong {{ font-size: 17px; }}
    .notes {{ margin-top: 24px; padding: 14px 16px; background: #f8fafc; border-left: 4px solid #d9a441; font-size: 13px; color: #334155; border-radius: 0 8px 8px 0; }}
    .actions {{ margin-top: 24px; text-align: right; }}
    .btn {{ background: #111827; color: #fff; border: 0; padding: 10px 18px; border-radius: 8px; font-weight: 700; cursor: pointer; }}
    @media print {{ body {{ background: #fff; padding: 0; }} .sheet {{ box-shadow: none; padding: 20px; }} .actions {{ display: none; }} }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="head">
      <div>
        <div class="brand">{html.escape(q['seller']['name'])}</div>
        <div class="muted">{html.escape(q['seller']['contact'] or 'Professional Video Editing & Motion Production')}</div>
      </div>
      <div class="qid">
        <div class="tag">QUOTATION</div>
        <div class="muted"><strong>{html.escape(q['quote_id'])}</strong><br/>Date: {html.escape(q['created_at'])}<br/>Valid Until: {html.escape(q['valid_until'])}</div>
      </div>
    </div>
    <div class="parties">
      <div class="box">
        <h4>Prepared For</h4>
        <div><strong>{html.escape(q['client']['name'])}</strong></div>
        <div class="muted">{html.escape(q['client']['contact'])}</div>
      </div>
      <div class="box">
        <h4>Project Scope</h4>
        <div><strong>{html.escape(q['project_title'])}</strong></div>
        <div class="muted">Turnaround: ~{q['turnaround_days']} day(s) · Revisions included: {q['included_revisions']}</div>
      </div>
    </div>
    <div class="table-wrap" tabindex="0" role="region" aria-label="Quotation line items">
      <table>
        <thead><tr><th>Service / Deliverable</th><th class="num">Qty</th><th class="num">Rate</th><th class="num">Total</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    <table class="totals">
      <tr><td>Subtotal</td><td class="num">{_money(t['subtotal'], cur)}</td></tr>
      {disc_row}
      {tax_row}
      <tr class="grand"><td>Total ({cur})</td><td class="num">{_money(t['grand_total'], cur)}</td></tr>
    </table>
    <div class="pay-split">
      <div class="pill"><span>Advance to Start ({t['advance_pct']:.0f}%)</span><strong>{_money(t['advance_amount'], cur)}</strong></div>
      <div class="pill"><span>Balance on Final Approval</span><strong>{_money(t['balance_amount'], cur)}</strong></div>
    </div>
    <div class="notes">{html.escape(q['notes'])}</div>
    <div class="actions"><button type="button" class="btn" onclick="window.print()">Print / Save as PDF</button></div>
  </div>
</body>
</html>
"""


def list_client_quotes(client_slug: str) -> list[dict[str, Any]]:
    qdir = CLIENTS_DIR / safe_slug(client_slug) / "02_auto_workspace" / "quotes"
    if not qdir.exists():
        return []
    out: list[dict[str, Any]] = []
    for f in sorted(qdir.glob("quote_v*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8-sig"))
            out.append(d)
        except Exception:
            pass
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.6 — Universal Quotation Maker & Pricing Engine.")
    ap.add_argument("--catalog", action="store_true", help="Print default packages & add-ons JSON")
    ap.add_argument("--client", default="demo_client")
    ap.add_argument("--client-name", default="")
    ap.add_argument("--client-contact", default="")
    ap.add_argument("--seller", default="Your Video Editing Studio")
    ap.add_argument("--seller-contact", default="")
    ap.add_argument("--title", default="Video Editing Services")
    ap.add_argument("--package", default="reel_pro_bespoke")
    ap.add_argument("--qty", type=int, default=1)
    ap.add_argument("--addons", default="", help="Comma-separated add-on IDs")
    ap.add_argument("--currency", choices=["INR", "USD"], default="INR")
    ap.add_argument("--discount-pct", type=float, default=0.0)
    ap.add_argument("--discount-flat", type=float, default=0.0)
    ap.add_argument("--gst", type=float, default=0.0, help="Tax / GST percentage (e.g. 18)")
    ap.add_argument("--advance-pct", type=float, default=50.0)
    ap.add_argument("--valid-days", type=int, default=14)
    ap.add_argument("--notes", default="")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()

    if args.catalog:
        print(json.dumps(get_pricing_catalog(), indent=2, ensure_ascii=False))
        return

    addons = [a.strip() for a in args.addons.split(",") if a.strip()]
    q = build_quotation(
        client_slug=args.client,
        client_name=args.client_name,
        client_contact=args.client_contact,
        seller_name=args.seller,
        seller_contact=args.seller_contact,
        project_title=args.title,
        package_id=args.package,
        qty=args.qty,
        addon_ids=addons,
        currency=args.currency,
        discount_pct=args.discount_pct,
        discount_flat=args.discount_flat,
        tax_pct=args.gst,
        advance_pct=args.advance_pct,
        valid_days=args.valid_days,
        notes=args.notes,
        out_dir=Path(args.out_dir) if args.out_dir else None,
    )
    print(json.dumps(q, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
