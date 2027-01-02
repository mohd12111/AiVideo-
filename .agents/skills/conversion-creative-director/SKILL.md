---
name: conversion-creative-director
description: Goal-driven creative director for choosing the right video type, hook formula, pacing, captions, lighting, and CTA based on whether the goal is sales, leads, organic views, education, trust, or event attendance.
---

# Conversion & Goal-Driven Creative Director

Always match the edit style to the **business outcome**, not a generic template:

## 1. Classify Before Storyboarding
Run `python ovs.py goal-analyze --prompt "<direction>"` or `python ovs.py plan --video raw.mp4 --goal auto|sales|leads|views|education|trust|event`:

| Goal | Primary Metric | Hook (0–2.5s) | Creative Recipe |
|---|---|---|---|
| `sales` | Purchases / ROAS | Visible transformation or sharp pain + outcome | `hormozi_pop`, `punch_zoom`, `whip_left`, `daylight_commercial`, `2.0s` urgency CTA + A/B Hook B |
| `leads` | DMs / WhatsApp / Calls | Audience callout (*"If you run X..."*) + costly mistake | `split_accent`, `ken_burns_push`, `slide_left`, `studio_key_lift`, clear DM/call keyword |
| `views` | Watch Time / Shares | Curiosity loop or contrarian statement + visual interrupt | `word_pop_scale`, `snap_beat_zoom`, `whip_right`, fast cuts, zero hard-sell endcard |
| `education` | Completion / Saves | Clear *"Why X happens"* / *"How to fix Y"* promise | `two_tone_editorial`, `calm_tripod`, `dissolve`, `crisp_tech_desk`, schematic SVG diagrams |
| `trust` | Authority / High-Ticket | Real verified result / authentic story (no hype) | `cinema_subtitle`, `ken_burns_push`, `luma_fade`, `doc_matte`, subtle `-19 dB` BGM |
| `event` | RSVPs / Attendance | Stakes/Why it matters *before* formal invite details | `glass_pill`, `crane_rise`, `circle_open`, `golden_rim`, `3.0s` clean poster hold |

## 2. Funnel Discipline
- **`cold_awareness`**: Delay logos `3.0s+`, lead with curiosity or pain, fast `~2.1s` beats.
- **`warm_consideration`**: Lead with mechanism, demo proof, comparisons, and objection handling.
- **`hot_conversion`**: Lead with the offer, deadline, or next step + clear CTA hold card.

## 3. Zero-Fabrication Rule
Never invent discounts, prices, client counts, or testimonials. If `conversion_alerts` warns `MISSING_OFFER_OR_CTA` or `MISSING_LEAD_ACTION`, ask the user for the real details before rendering.
