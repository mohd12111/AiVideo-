#!/usr/bin/env python3
"""
Open Video Studio — Script-Driven Emotion, Hand, Face & Body Action Director.

Parses plain scripts (and optional inline cues like [laugh], [cry], [pause 1.2s],
[walk_in], [point], [count_1_2_3]) into a structured `avatar_timeline.json` and
human-readable `AVATAR_DIRECTOR_SHEET.md`. Zero local AI models required!
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

TAG_RE = re.compile(r"\[([a-zA-Z0-9_\-.,\s]+)\]")
PAUSE_RE = re.compile(r"pause\s*([0-9]*\.?[0-9]+)\s*s?", re.I)

EMOTION_TAGS = {
    "laugh": ("laugh", "squint eyes, warm grin, shoulders bounce"),
    "smile": ("smile", "soft warm smile, relaxed brows, natural blink"),
    "cry": ("cry", "soft eyebrows up, slow blink, gentle solemn mouth"),
    "sad": ("cry", "solemn expression, soft gaze, slower cadence"),
    "serious": ("serious", "grounded neutral gaze, steady eyebrows"),
    "surprise": ("surprise", "quick eyebrow raise, brief wide-eye reaction"),
    "excited": ("excited", "bright eyes, lifted cheeks, energetic nod"),
    "thinking": ("thinking", "subtle gaze shift, gentle pause before speaking"),
    "neutral": ("neutral", "relaxed natural face, irregular blinks"),
}

HAND_TAGS = {
    "wave": "wave_greeting",
    "open_palm": "open_palm_explain",
    "point": "point_emphasis",
    "count_1_2_3": "count_fingers_123",
    "count": "count_fingers_123",
    "chest_touch": "hand_on_chest",
    "shrug": "relaxed_shrug",
    "rest": "hands_relaxed_rest",
}

BODY_TAGS = {
    "walk_in": ("walk_in", "wide_full_body"),
    "walk": ("walk_step", "wide_full_body"),
    "step_forward": ("step_forward", "three_quarter"),
    "weight_shift": ("weight_shift", "waist_up"),
    "sit_talk": ("seated_relaxed", "waist_up"),
    "stand_still": ("stand_grounded", "waist_up"),
}


def _infer_performance(text: str, idx: int, total: int) -> dict[str, Any]:
    low = text.lower()
    emotion = "neutral"
    emotion_note = "relaxed natural face, irregular blinks"
    hand = "open_palm_explain"
    body = "weight_shift"
    framing = "waist_up"

    if idx == 0:
        emotion, emotion_note = "smile", "warm greeting smile, engaging eye contact"
        hand = "wave_greeting"
        body, framing = "step_forward", "three_quarter"
    elif idx == total - 1:
        emotion, emotion_note = "smile", "confident closing smile"
        hand = "open_palm_explain"
        body, framing = "stand_grounded", "wide_full_body"
    elif any(w in low for w in ("haha", "funny", "laugh", "joke", "hilarious")):
        emotion, emotion_note = EMOTION_TAGS["laugh"]
        hand, body = "relaxed_shrug", "weight_shift"
    elif any(w in low for w in ("sad", "cry", "pain", "loss", "struggle", "heartbreak", "tears", "alone")):
        emotion, emotion_note = EMOTION_TAGS["cry"]
        hand, body, framing = "hand_on_chest", "stand_grounded", "close_up_emotion"
    elif any(w in low for w in ("wow", "shock", "unbelievable", "secret", "wait!", "stop")):
        emotion, emotion_note = EMOTION_TAGS["surprise"]
        hand, body = "point_emphasis", "step_forward"
    elif re.search(r"\b(1|2|3|first|second|third|three|steps|reasons|tips)\b", low):
        emotion, emotion_note = EMOTION_TAGS["serious"]
        hand, body = "count_fingers_123", "weight_shift"
    elif "..." in text or "?" in text:
        emotion, emotion_note = EMOTION_TAGS["thinking"]
        hand, body = "hands_relaxed_rest", "stand_grounded"
    elif idx % 3 == 0:
        hand, body = "hands_relaxed_rest", "stand_grounded"

    return {
        "emotion": emotion,
        "emotion_note": emotion_note,
        "hand_motion": hand,
        "body_motion": body,
        "framing": framing,
    }


def _split_sentences(script_text: str) -> list[str]:
    raw_lines = [ln.strip() for ln in script_text.replace("\r\n", "\n").split("\n") if ln.strip()]
    chunks: list[str] = []
    for ln in raw_lines:
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", ln)
        chunks.extend([p.strip() for p in parts if p.strip()])
    return chunks


def _estimate_duration_s(spoken_text: str, pause_after_s: float) -> float:
    words = len(re.findall(r"\S+", spoken_text))
    # Natural conversational pace ~2.4 words/sec
    speech_s = max(1.6, round(words / 2.4, 2))
    return round(speech_s + pause_after_s, 2)


def direct_script(script_text: str, client_slug: str = "avatar_client", episode: str = "episode_01") -> dict[str, Any]:
    """Convert raw script text into a structured full-body acting timeline."""
    chunks = _split_sentences(script_text)
    if not chunks:
        chunks = ["Hello, welcome back! Let me show you something amazing today."]

    scenes: list[dict[str, Any]] = []
    cursor = 0.0
    total = len(chunks)

    for idx, chunk in enumerate(chunks):
        tags = [t.strip().lower() for t in TAG_RE.findall(chunk)]
        spoken = TAG_RE.sub("", chunk).strip()
        spoken = re.sub(r"\s{2,}", " ", spoken)

        perf = _infer_performance(spoken or chunk, idx, total)
        pause_after = 0.35 if idx < total - 1 else 0.6

        for t in tags:
            pm = PAUSE_RE.fullmatch(t)
            if pm:
                pause_after = max(pause_after, float(pm.group(1)))
                continue
            if t in EMOTION_TAGS:
                perf["emotion"], perf["emotion_note"] = EMOTION_TAGS[t]
            if t in HAND_TAGS:
                perf["hand_motion"] = HAND_TAGS[t]
            if t in BODY_TAGS:
                perf["body_motion"], perf["framing"] = BODY_TAGS[t]

        if not spoken:
            continue

        dur = _estimate_duration_s(spoken, pause_after)
        # Anti-AI pacing rule: suggest B-roll cutaway when consecutive avatar beat gets long
        cutaway_suggestion = "broll_overlay" if (dur > 5.5 or (idx % 2 == 1 and idx not in (0, total - 1))) else "avatar_primary"
        model_hint = "mimicmotion_fullbody" if perf["body_motion"] in ("walk_in", "walk_step", "step_forward") else "echomimicv2_hands"

        scenes.append({
            "scene_id": f"scene_{len(scenes) + 1:02d}",
            "start_s": round(cursor, 2),
            "end_s": round(cursor + dur, 2),
            "duration_s": dur,
            "pause_after_s": round(pause_after, 2),
            "spoken_text": spoken,
            "emotion": perf["emotion"],
            "emotion_note": perf["emotion_note"],
            "hand_motion": perf["hand_motion"],
            "body_motion": perf["body_motion"],
            "framing": perf["framing"],
            "cutaway": cutaway_suggestion,
            "cloud_engine": model_hint,
        })
        cursor += dur

    return {
        "client": client_slug,
        "episode": episode,
        "total_duration_s": round(cursor, 2),
        "scene_count": len(scenes),
        "anti_ai_rules": {
            "max_unbroken_avatar_s": 5.5,
            "target_avatar_ratio": "45-55% (rest B-roll / motion callouts)",
            "room_tone_bed": True,
            "color_match_background": True,
        },
        "scenes": scenes,
    }


def render_director_markdown(timeline: dict[str, Any]) -> str:
    lines = [
        f"# Avatar Director Sheet — {timeline['client']} / {timeline['episode']}",
        "",
        f"- **Scenes:** {timeline['scene_count']}",
        f"- **Estimated Duration:** {timeline['total_duration_s']}s",
        "- **Local PC Models:** None (100% Free Cloud GPU — Kaggle / Google Colab)",
        "",
        "| Scene | Time | Emotion | Hands | Body / Legs | Framing | Engine | Spoken Line |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for sc in timeline["scenes"]:
        lines.append(
            f"| `{sc['scene_id']}` | {sc['start_s']:.1f}–{sc['end_s']:.1f}s | **{sc['emotion']}** | "
            f"`{sc['hand_motion']}` | `{sc['body_motion']}` | `{sc['framing']}` | `{sc['cloud_engine']}` | "
            f"{sc['spoken_text'].replace('|', '/')} |"
        )
    lines.append("")
    return "\n".join(lines)


def save_timeline(timeline: dict[str, Any], out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_p = out_dir / "avatar_timeline.json"
    md_p = out_dir / "AVATAR_DIRECTOR_SHEET.md"
    json_p.write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_p.write_text(render_director_markdown(timeline), encoding="utf-8")
    return {"json": str(json_p), "markdown": str(md_p)}
