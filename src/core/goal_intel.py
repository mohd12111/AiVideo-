#!/usr/bin/env python3
"""Open Video Studio — Goal-Driven Video Type & Conversion Intelligence.

Classifies raw video + transcript + prompt + brief across 3 axes:
  1. Business Goal: sales | leads | views | education | trust | event
  2. Funnel Stage: cold_awareness | warm_consideration | hot_conversion
  3. Content Type (16 types incl. direct_response_ad, lead_gen_dm_funnel, viral_reach_hook, ...)

Strictly zero-fabrication: only surfaces verified facts/numbers from brief or transcript
and flags missing conversion elements (e.g. missing offer/CTA for sales).

CLI:
  python ovs.py goal-analyze --prompt "Sell skincare serum 20% off" [--goal auto]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PLAYBOOKS_PATH = ROOT / "presets" / "conversion_playbooks" / "conversion_playbooks.json"

VALID_GOALS = ("sales", "leads", "views", "education", "trust", "event")


def load_playbooks() -> dict[str, Any]:
    return json.loads(PLAYBOOKS_PATH.read_text(encoding="utf-8"))


def _score_goals(corpus: str, video_type: str, total_dur: float, is_vertical: bool) -> tuple[str, int, list[str]]:
    scores: dict[str, int] = {g: 0 for g in VALID_GOALS}
    reasons: list[str] = []

    kw_map: dict[str, tuple[tuple[str, ...], int, str]] = {
        "sales": (
            ("buy", "shop", "order", "discount", "% off", "off ", "sale", "price", "rs ", "$", "checkout", "cart", "offer", "limited", "combo", "pack", "direct response"),
            26,
            "Offer/pricing/order intent detected",
        ),
        "leads": (
            ("lead", "leads", "dm ", "dm us", "whatsapp", "book a call", "consultation", "inquiry", "enquire", "quote", "audit", "demo", "free call", "b2b", "agency", "client"),
            28,
            "DM/WhatsApp/call-booking lead-gen intent detected",
        ),
        "views": (
            ("viral", "views", "reach", "reel", "tiktok", "shorts", "algorithm", "hook", "share", "save this", "watch till", "stop scrolling", "pattern interrupt"),
            25,
            "Organic reach/retention/viral hook intent detected",
        ),
        "education": (
            ("how to", "tutorial", "explain", "explainer", "step", "guide", "learn", "education", "educational", "why ", "what is", "mistake", "lesson", "course"),
            24,
            "Educational/step-by-step explainer intent detected",
        ),
        "trust": (
            ("testimonial", "review", "case study", "trusted", "client story", "result", "proof", "authority", "documentary", "founder", "years"),
            24,
            "Social proof/authority/trust intent detected",
        ),
        "event": (
            ("invite", "invitation", "event", "sgm", "agm", "meeting", "webinar", "workshop", "grand opening", "rsvp", "venue", "hall", "sunday", "saturday", "register"),
            28,
            "Event/meeting/invitation attendance intent detected",
        ),
    }

    for goal, (kws, weight, reason) in kw_map.items():
        hits = sum(1 for k in kws if k in corpus)
        if hits:
            scores[goal] += hits * weight
            reasons.append(f"{reason} ({hits} signal(s))")

    # Visual / structural priors when text is sparse
    if video_type == "photo_slideshow_ad":
        scores["sales"] += 20
    elif video_type == "screen_tutorial":
        scores["education"] += 22
    elif video_type == "testimonial_review":
        scores["trust"] += 24
    elif video_type == "broll_montage" and is_vertical and total_dur <= 35:
        scores["views"] += 15
    elif video_type == "talking_head" and total_dur <= 60 and max(scores.values()) == 0:
        scores["education"] += 16

    best_goal = max(VALID_GOALS, key=lambda g: scores[g])
    top_score = scores[best_goal]
    if top_score == 0:
        return "education", 62, ["Defaulted to educational clarity profile (no explicit offer/lead/event keywords)."]
    conf = min(98, max(60, 52 + top_score))
    return best_goal, conf, reasons


def _infer_funnel_stage(goal: str, corpus: str) -> str:
    if any(w in corpus for w in ("retargeting", "last chance", "today only", "limited", "checkout", "order now", "book now", "rsvp", "venue")):
        return "hot_conversion"
    if goal in ("sales", "event") and any(w in corpus for w in ("off", "price", "offer", "date", "time")):
        return "hot_conversion"
    if goal in ("leads", "trust") or any(w in corpus for w in ("demo", "case study", "comparison", "vs ", "review", "how it works")):
        return "warm_consideration"
    return "cold_awareness"


def _infer_content_type(goal: str, video_type: str, corpus: str, total_dur: float, is_vertical: bool) -> tuple[str, int]:
    if goal == "event":
        return "event_invitation_notice", 90
    if goal == "sales":
        if any(w in corpus for w in ("ugc", "unboxing", "creator", "tried", "honest")):
            return "ugc_creator_ad", 88
        if any(w in corpus for w in ("myth", "objection", "worth it", "expensive", "vs ")):
            return "objection_buster_sales", 87
        if any(w in corpus for w in ("visit", "store", "location", "near you", "cafe", "clinic")):
            return "local_business_promo", 85
        if video_type in ("broll_montage", "photo_slideshow_ad"):
            return "direct_response_ad", 90
        return "converting_ad_offer", 90
    if goal == "leads":
        if any(w in corpus for w in ("dm ", "whatsapp", "comment", "keyword")):
            return "lead_gen_dm_funnel", 89
        return "founder_update" if video_type == "talking_head" and total_dur > 75 else "lead_gen_dm_funnel", 84
    if goal == "views":
        return "viral_reach_hook", 88
    if goal == "trust":
        if total_dur >= 90 and not is_vertical:
            return "mini_documentary", 84
        return "testimonial_proof", 88
    # education
    if video_type == "screen_tutorial" or any(w in corpus for w in ("how to", "step", "tutorial", "walkthrough")):
        return "how_to_tutorial", 86
    return "educational_explainer", 86


def _missing_conversion_alerts(goal: str, brief: dict[str, Any], corpus: str) -> list[str]:
    alerts: list[str] = []
    if goal == "sales" and not (brief.get("offer") or brief.get("cta") or any(w in corpus for w in ("off", "price", "order", "buy", "shop"))):
        alerts.append("MISSING_OFFER_OR_CTA: Goal is 'sales', but no explicit offer, price, or purchase CTA was found in brief/script.")
    if goal == "leads" and not (brief.get("cta") or any(w in corpus for w in ("dm", "whatsapp", "call", "book", "link", "form"))):
        alerts.append("MISSING_LEAD_ACTION: Goal is 'leads', but no clear next step (DM keyword, WhatsApp, or booking link) was found.")
    if goal == "event" and not any(w in corpus for w in ("am", "pm", "hall", "venue", "date", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec", "202")):
        alerts.append("MISSING_EVENT_DETAILS: Goal is 'event', ensure date, time, and venue are present in brief or script.")
    return alerts


def classify_goal_and_funnel(
    *,
    prompt: str = "",
    transcript_text: str = "",
    brief: dict[str, Any] | None = None,
    video_type: str = "presenter_product_demo",
    total_dur: float = 30.0,
    is_vertical: bool = True,
    requested_goal: str = "auto",
) -> dict[str, Any]:
    pb_all = load_playbooks()
    brief = brief or {}
    brief_text = " ".join(str(brief.get(k, "")) for k in (
        "business_type", "hook_a", "hook_b", "key_benefit", "offer", "trust_fact", "cta", "title", "goal", "audience",
    ))
    corpus = f"{prompt} {transcript_text} {brief_text}".lower()

    req = (requested_goal or "auto").strip().lower()
    if req in VALID_GOALS:
        goal, goal_conf, reasons = req, 100, [f"Explicitly requested goal='{req}'."]
    else:
        goal, goal_conf, reasons = _score_goals(corpus, video_type, total_dur, is_vertical)

    funnel_stage = _infer_funnel_stage(goal, corpus)
    content_type, content_conf = _infer_content_type(goal, video_type, corpus, total_dur, is_vertical)

    goal_pb = dict((pb_all.get("goals") or {}).get(goal, {}))
    funnel_meta = dict((pb_all.get("funnel_rules") or {}).get(funnel_stage, {}))
    alerts = _missing_conversion_alerts(goal, brief, corpus)

    hook_a = str(brief.get("hook_a") or "").strip() or f"[{goal.upper()} HOOK A] {goal_pb.get('hook_formula', 'Direct outcome hook')}"
    hook_b = str(brief.get("hook_b") or "").strip() or f"[{goal.upper()} HOOK B] Question / contrarian curiosity angle from verified facts"

    return {
        "goal": goal,
        "goal_label": goal_pb.get("label", goal.title()),
        "goal_confidence": goal_conf,
        "funnel_stage": funnel_stage,
        "funnel_label": funnel_meta.get("label", funnel_stage),
        "content_type": content_type,
        "content_type_confidence": content_conf,
        "primary_metric": goal_pb.get("primary_metric", ""),
        "hook_formula": goal_pb.get("hook_formula", ""),
        "beat_structure": goal_pb.get("beat_structure", []),
        "funnel_guidance": funnel_meta.get("guidance", ""),
        "ab_hooks_recommended": bool(goal_pb.get("ab_hooks_recommended", False)),
        "hook_variants": {"hook_a": hook_a, "hook_b": hook_b},
        "conversion_alerts": alerts,
        "reasons": reasons,
        "recommended_style": {
            "caption_style": goal_pb.get("caption_style", "editorial_frameless"),
            "caption_type": goal_pb.get("caption_type", "phrase_block"),
            "camera_style": goal_pb.get("camera_style", "ken_burns_push"),
            "transition": goal_pb.get("transition", "dissolve"),
            "lighting_preset": goal_pb.get("lighting_preset", "daylight_commercial"),
            "lut": goal_pb.get("lut", "neutral_film_balance.cube"),
            "voice_preset": goal_pb.get("voice_preset", "broadcast_warm"),
            "duck_preset": goal_pb.get("duck_preset", "balanced"),
            "music_gap_db": int(goal_pb.get("music_gap_db", 18)),
            "target_lufs": int(goal_pb.get("target_lufs", -14)),
            "cta_hold_sec": float(goal_pb.get("cta_hold_sec", 1.8)),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio — Goal & Conversion Intelligence")
    ap.add_argument("--prompt", default="", help="Creative direction or campaign description")
    ap.add_argument("--transcript", default="", help="Optional spoken transcript text")
    ap.add_argument("--brief", type=Path, default=None, help="Optional brief.json / ad_brief.json")
    ap.add_argument("--goal", default="auto", choices=["auto", *VALID_GOALS])
    ap.add_argument("--video-type", default="presenter_product_demo")
    ap.add_argument("--duration", type=float, default=30.0)
    args = ap.parse_args()

    brief_data: dict[str, Any] = {}
    if args.brief and args.brief.exists():
        brief_data = json.loads(args.brief.read_text(encoding="utf-8"))

    res = classify_goal_and_funnel(
        prompt=args.prompt,
        transcript_text=args.transcript,
        brief=brief_data,
        video_type=args.video_type,
        total_dur=args.duration,
        requested_goal=args.goal,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
