#!/usr/bin/env python3
"""
Open Video Studio v7.0.0 — 7-Agent Self-Healing Video Crew (Agentic Mode).

Turns a single-shot edit into a transparent, self-correcting multi-agent workflow:
  1. Director Agent       -> Reads prompt, brand style & revision history
  2. Script Agent         -> Aligns faster-whisper transcript & builds scene EDL
  3. Visual Scout Agent   -> Uses local + free stock B-roll + Vision AI ranking
  4. Motion & 3D Agent    -> Prepares animated overlays & detects HyperFrames/Blender
  5. Audio Engineer Agent -> RNNoise denoising, librosa BPM, ducked mix & LUFS check
  6. Color & Clarity      -> Exposure fix, brand LUT & non-destructive sharpness
  7. Critic / QA Agent    -> Vision contact sheet + deterministic gates + auto-patch (max 2 passes)

Logs every step live to the Studio Job Queue and saves the full `agent_trace[]`
inside the version's `.meta.json` sidecar so you see exact decisions & score deltas.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any, Callable

import scene_builder
import vision_reviewer

LogFn = Callable[[str], None]
ProgFn = Callable[[int, str], None]


def run_agentic_edit(
    source_video: Path,
    scenes_dir: Path,
    clean_out: Path,
    *,
    prompt: str,
    pacing: str = "auto",
    transition_style: str = "auto",
    caption_style: str = "auto",
    caption_placement: str = "auto",
    camera_style: str = "auto",
    music_mode: str = "auto",
    lut_path: Path | None = None,
    clarity: float = 0.14,
    fix_exposure: bool = True,
    target_lufs: float = -14.0,
    enable_split: bool = True,
    enable_elements: bool = True,
    enable_broll: bool = True,
    enable_sfx: bool = True,
    enable_captions: bool = True,
    enable_progress_bar: bool = True,
    episode_title: str = "",
    accent_hex: str = "#2563eb",
    client_dir: Path | None = None,
    ep_raw_dir: Path | None = None,
    analysis_dir: Path | None = None,
    custom_edl: dict[str, Any] | None = None,
    priority_broll_paths: list[Path] | None = None,
    priority_music_path: Path | None = None,
    brief_notes: str = "",
    business_summary: str = "",
    max_passes: int = 2,
    log_cb: LogFn | None = None,
    progress_cb: ProgFn | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the 7-agent edit with up to `max_passes` self-healing render passes."""
    trace: list[dict[str, Any]] = []
    t_start = time.time()

    def _emit(agent: str, msg: str, status: str = "ok") -> None:
        entry = {"agent": agent, "status": status, "message": msg, "t": round(time.time() - t_start, 1)}
        trace.append(entry)
        if log_cb:
            log_cb(f"[{agent}] {msg}")

    def _prog(pct: int, msg: str) -> None:
        if progress_cb:
            progress_cb(pct, msg)

    # Agent 1: Director
    _emit("Director", f"Brief locked — cap={caption_style} ({caption_placement}) | cam={camera_style} | tx={transition_style}")
    _prog(14, "[Crew 1/7] Director planning arc & visual style...")

    # Agent 3 (pre-rank attached B-roll if multiple files given!)
    ranked_broll = list(priority_broll_paths or [])
    if len(ranked_broll) > 1 and enable_broll:
        best, reason = vision_reviewer.rank_broll_candidates(
            prompt, ranked_broll, scenes_dir,
            client_dir=client_dir, brand_summary=business_summary,
        )
        if best and best in ranked_broll:
            ranked_broll.remove(best)
            ranked_broll.insert(0, best)
        _emit("Visual Scout", f"Pre-ranked {len(ranked_broll)} attached visuals -> {reason}")
    else:
        _emit("Visual Scout", "Will rank script-matched local & free stock B-roll (Coverr/Unsplash/Openverse/Wikimedia/NASA)")

    # Agent 4: Motion & 3D capabilities
    hf_on = bool(shutil.which("hyperframes"))
    bl_on = bool(shutil.which("blender"))
    _emit("Motion & 3D", f"Engines ready — HyperFrames={'ON' if hf_on else 'off'}, Blender={'ON' if bl_on else 'off'}, Pillow=ON")

    cur_clarity = max(0.0, min(0.28, float(clarity)))
    cur_fix_exp = bool(fix_exposure)
    cur_lufs = float(target_lufs)
    cur_elements = bool(enable_elements)
    pass_history: list[dict[str, Any]] = []
    manifest: dict[str, Any] = {}
    last_critique: dict[str, Any] = {}

    for pass_num in range(1, max(1, min(max_passes, 2)) + 1):
        pass_tag = f"Pass {pass_num}/{max_passes}"
        base_pct = 20 if pass_num == 1 else 62
        span_pct = 38 if max_passes > 1 else 62
        _prog(base_pct, f"[Crew · {pass_tag}] Building scenes, audio & color...")
        _emit("Script & Edit", f"{pass_tag}: clarity={cur_clarity:.2f}, fix_exposure={cur_fix_exp}, elements={cur_elements}, lufs={cur_lufs}")

        pass_scenes_dir = scenes_dir if pass_num == 1 else (scenes_dir.parent / f"{scenes_dir.name}_p{pass_num}")

        def _inner_prog(p: int, m: str, bp: int = base_pct, sp: int = span_pct) -> None:
            mapped = bp + int((max(0, min(100, p)) / 100.0) * sp)
            _prog(mapped, f"[{pass_tag}] {m}")

        manifest = scene_builder.build_multi_scene_edit(
            source_video,
            pass_scenes_dir,
            clean_out,
            prompt=prompt,
            pacing=pacing,
            transition_style=transition_style,
            caption_style=caption_style,
            caption_placement=caption_placement,
            camera_style=camera_style,
            music_mode=music_mode,
            lut_path=lut_path,
            clarity=cur_clarity,
            fix_exposure=cur_fix_exp,
            target_lufs=cur_lufs,
            enable_split=enable_split,
            enable_elements=cur_elements,
            enable_broll=enable_broll,
            enable_sfx=enable_sfx,
            enable_captions=enable_captions,
            enable_progress_bar=enable_progress_bar,
            episode_title=episode_title,
            accent_hex=accent_hex,
            client_dir=client_dir,
            ep_raw_dir=ep_raw_dir,
            analysis_dir=analysis_dir,
            custom_edl=custom_edl,
            priority_broll_paths=ranked_broll,
            priority_music_path=priority_music_path,
            brief_notes=brief_notes,
            business_summary=business_summary,
            progress_cb=_inner_prog,
        )

        ca = manifest.get("creative_applied") or {}
        _emit("Audio Engineer", f"Music={ca.get('music_track') or 'none'}, SFX={ca.get('sfx_count', 0)}, Tools={', '.join(ca.get('tools_used') or [])}")
        _emit("Color & Clarity", f"LUT={manifest.get('lut') or 'auto'}, clarity={cur_clarity:.2f}, grain=0")

        # Agent 7: Critic / QA Gate Check (deterministic + Vision AI contact sheet!)
        _prog(min(88, base_pct + span_pct + 4), f"[Crew 7/7 · {pass_tag}] Critic inspecting frames & audio...")
        critique = vision_reviewer.critique_rendered_video(
            source_video, clean_out, pass_scenes_dir,
            prompt=prompt, target_lufs=cur_lufs,
        )
        last_critique = critique
        v_info = critique.get("vision") or {}
        m_out = (critique.get("metrics") or {}).get("output") or {}
        lufs_meas = (critique.get("metrics") or {}).get("lufs")
        issues = critique.get("issues") or []
        pass_history.append({
            "pass": pass_num,
            "passed": bool(critique.get("pass")),
            "vision_used": bool(v_info.get("used")),
            "vision_model": v_info.get("model", ""),
            "vision_score": v_info.get("score"),
            "sharpness": m_out.get("sharpness"),
            "lufs": lufs_meas,
            "issues_count": len(issues),
            "issues": issues,
        })

        v_txt = f"vision={v_info.get('score', 'n/a')}/100 ({v_info.get('model') or 'offline'})"
        _emit(
            "Critic / QA",
            f"{pass_tag}: {'PASS' if critique['pass'] else 'AUTO-FIXING'} | {v_txt} | "
            f"sharp={m_out.get('sharpness', '?')} | lufs={lufs_meas if lufs_meas is not None else '?'} | "
            f"issues={len(issues)}",
            status="ok" if critique["pass"] else "warn",
        )

        # Decide whether to run self-healing Pass 2
        patches = critique.get("patches") or {}
        if critique.get("pass") or not patches or pass_num >= max_passes:
            break

        changed_desc = []
        if patches.get("clarity_delta"):
            new_c = min(0.28, round(cur_clarity + float(patches["clarity_delta"]), 2))
            if new_c > cur_clarity:
                cur_clarity = new_c
                changed_desc.append(f"clarity->{cur_clarity:.2f}")
        if patches.get("fix_exposure") and not cur_fix_exp:
            cur_fix_exp = True
            changed_desc.append("fix_exposure->ON")
        if "enable_elements" in patches and cur_elements != bool(patches["enable_elements"]):
            cur_elements = bool(patches["enable_elements"])
            changed_desc.append(f"elements->{cur_elements}")
        if not changed_desc:
            break
        _emit("Critic / QA", f"Self-healing patch applied for Pass {pass_num + 1}: {', '.join(changed_desc)}", status="warn")

    agent_report = {
        "mode": "agentic_crew",
        "passes_run": len(pass_history),
        "passed_all_gates": bool(last_critique.get("pass", True)),
        "pass_history": pass_history,
        "vision_summary": (last_critique.get("vision") or {}).get("summary", ""),
        "vision_score": (last_critique.get("vision") or {}).get("score"),
        "lufs": (last_critique.get("metrics") or {}).get("lufs"),
        "elapsed_sec": round(time.time() - t_start, 1),
        "trace": trace,
    }
    return manifest, agent_report
