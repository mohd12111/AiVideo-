#!/usr/bin/env python3
"""
Smart 4-Stem Actor Voice & Background Music Auto-Balance Mixer v2 (zero AI tokens, FFmpeg native).
Fixes blind music_vol=0.20 by MEASURING real integrated LUFS of BOTH the actor voice AND music
via ebur128 BEFORE mixing — so a loud -8 LUFS song never drowns a quiet -28 LUFS phone voice!

Features:
  - Auto-measures voice_lufs & music_lufs_raw, applies exact gain for --music-gap-db (default 18 dB)
  - 4 Voice Clarity Presets: natural | broadcast_warm | phone_rescue | loud_clear
  - 4 Music Ducking Presets: balanced | voice_first | subtle | off
  - Smooth end-card swell (+6 dB), RNNoise denoising (optional), manual dB overrides
  - Saves audio_balance.json proof report + supports --preview-sec 5 fast test!

Usage:
  python ovs.py cinema-mix --voice v.wav --music m.mp3 --target social --out master.wav
  python ovs.py cinema-mix --voice v.wav --music m.mp3 --voice-preset phone_rescue --duck-preset voice_first --music-gap-db 20 --out master.wav
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RNNOISE_MODEL = ROOT / "assets" / "models" / "sh.rnnn"

LOUDNESS_TARGETS = {
    "social":  (-14.0, -1.2, 6.0),
    "youtube": (-14.0, -1.2, 7.0),
    "podcast": (-16.0, -1.5, 6.0),
    "cinema":  (-24.0, -2.0, 12.0),
}

VOICE_PRESETS = {
    "natural":        "highpass=f=75,equalizer=f=3200:width_type=o:width=1.2:g=1.6,acompressor=threshold=-20dB:ratio=2.4:attack=14:release=150",
    "broadcast_warm": "highpass=f=70,equalizer=f=180:width_type=o:width=1.0:g=2.0,equalizer=f=3500:width_type=o:width=1.2:g=2.4,acompressor=threshold=-22dB:ratio=3.2:attack=10:release=160",
    "phone_rescue":   "highpass=f=95,equalizer=f=300:width_type=o:width=1.4:g=-3.0,equalizer=f=3800:width_type=o:width=1.4:g=3.2,acompressor=threshold=-26dB:ratio=4.0:attack=8:release=140",
    "loud_clear":     "highpass=f=80,equalizer=f=280:width_type=o:width=1.3:g=-1.8,equalizer=f=3600:width_type=o:width=1.2:g=2.8,acompressor=threshold=-24dB:ratio=4.2:attack=8:release=120",
}

DUCK_PRESETS = {
    "balanced":    {"ratio": 6, "threshold": 0.025, "attack": 40, "release": 320, "gap_bias": 0.0},
    "voice_first": {"ratio": 9, "threshold": 0.018, "attack": 28, "release": 380, "gap_bias": 3.0},
    "subtle":      {"ratio": 3, "threshold": 0.040, "attack": 65, "release": 260, "gap_bias": -4.0},
    "off":         None,
}


def _probe_duration(path: Path) -> float:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def measure_lufs(path: Path) -> tuple[float | None, float | None]:
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, text=True)
    i_vals = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", r.stderr)
    p_vals = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", r.stderr)
    return (float(i_vals[-1]) if i_vals else None), (float(p_vals[-1]) if p_vals else None)


def _esc_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace(":", "\\:")


def mix_cinema_bus(
    voice_path: Path,
    duration: float | None,
    out_path: Path,
    music_path: Path | None = None,
    ambience_path: Path | None = None,
    cues: list[dict] | None = None,
    target: str = "social",
    voice_preset: str = "natural",
    duck_preset: str = "balanced",
    music_gap_db: float = 18.0,
    voice_gain_db: float = 0.0,
    music_gain_db: float | None = None,
    no_denoise: bool = False,
    amb_vol: float = 0.06,
    tail_lift_sec: float = 3.5,
    preview_sec: float = 0.0,
    report_json: Path | None = None,
) -> dict:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    full_dur = float(duration) if (duration and duration > 0) else _probe_duration(voice_path)
    eff_dur = min(full_dur, preview_sec) if preview_sec > 0 else full_dur
    target_i, target_tp, target_lra = LOUDNESS_TARGETS.get(target, LOUDNESS_TARGETS["social"])

    voice_lufs, voice_peak = measure_lufs(voice_path)
    music_lufs, _ = measure_lufs(music_path) if (music_path and music_path.exists()) else (None, None)

    duck_cfg = DUCK_PRESETS.get(duck_preset, DUCK_PRESETS["balanced"])
    target_gap = music_gap_db + (duck_cfg["gap_bias"] if duck_cfg else 0.0)
    if music_gain_db is not None:
        applied_music_db = music_gain_db
    elif voice_lufs is not None and music_lufs is not None:
        # Place music exactly target_gap dB BELOW the actor voice before ducking
        applied_music_db = round((voice_lufs + voice_gain_db - target_gap) - music_lufs, 2)
    else:
        applied_music_db = -18.0
    applied_music_db = max(-42.0, min(6.0, applied_music_db))
    tail_gain_db = round(min(6.0, applied_music_db + 6.0), 2)

    inputs: list[str] = ["-i", str(voice_path)]
    fp: list[str] = []
    idx = 1
    mix_labels: list[str] = []

    # 1. Dialogue stem (optional RNNoise + voice clarity preset + manual gain)
    rnnoise_flt = ""
    if not no_denoise and voice_preset == "phone_rescue" and RNNOISE_MODEL.exists():
        rnnoise_flt = f"arnndn=m='{_esc_path(RNNOISE_MODEL)}',"
    v_chain = VOICE_PRESETS.get(voice_preset, VOICE_PRESETS["natural"])
    fp.append(
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"{rnnoise_flt}{v_chain},volume={voice_gain_db:.2f}dB,"
        f"apad=whole_dur={eff_dur:.3f},asplit=2[vox_main][vox_sc]"
    )
    mix_labels.append("[vox_main]")

    # 2. Continuous ambience / room-tone bed
    if ambience_path and ambience_path.exists():
        inputs += ["-stream_loop", "-1", "-i", str(ambience_path)]
        a_idx = idx; idx += 1
        fp.append(
            f"[{a_idx}:a]atrim=0:{eff_dur:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"lowpass=f=4500,highpass=f=90,volume={amb_vol:.3f},"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={max(0.3, eff_dur - 1.0):.2f}:d=1.0[amb]"
        )
    else:
        fp.append(
            f"anoisesrc=c=pink:r=48000:d={eff_dur:.3f}:a=0.0020,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"bandpass=f=320:width_type=o:width=2.5[amb]"
        )
    mix_labels.append("[amb]")

    # 3. Music stem (auto-measured dB gain + vocal pocket EQ + sidechain duck + end swell)
    if music_path and music_path.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
        m_idx = idx; idx += 1
        tail_st = max(0.5, eff_dur - tail_lift_sec)
        fade_st = max(0.4, eff_dur - 1.8)
        base_lin = 10.0 ** (applied_music_db / 20.0)
        tail_lin = 10.0 ** (tail_gain_db / 20.0)
        vol_expr = f"if(lt(t,{tail_st:.2f}),{base_lin:.5f},{tail_lin:.5f})"
        fp.append(
            f"[{m_idx}:a]atrim=0:{eff_dur:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"highpass=f=55,equalizer=f=260:width_type=o:width=1.4:g=-2.5,"
            f"equalizer=f=2400:width_type=o:width=1.8:g=-4.5,"
            f"volume='{vol_expr}':eval=frame,"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_st:.2f}:d=1.7[mus_pre]"
        )
        if duck_cfg:
            fp.append(
                f"[mus_pre][vox_sc]sidechaincompress=threshold={duck_cfg['threshold']}:"
                f"ratio={duck_cfg['ratio']}:attack={duck_cfg['attack']}:release={duck_cfg['release']}[mus_duck]"
            )
            mix_labels.append("[mus_duck]")
        else:
            fp.append("[vox_sc]anullsink")
            mix_labels.append("[mus_pre]")
    else:
        fp.append("[vox_sc]anullsink")

    # 4. Foley & impact SFX stem
    for i, cue in enumerate(cues or []):
        sf = Path(cue["file"])
        if not sf.exists():
            continue
        t_ms = int(round(max(0.0, float(cue["at"])) * 1000))
        vol = float(cue.get("volume", 0.24))
        max_dur = cue.get("max_duration")
        inputs += ["-i", str(sf)]
        s_idx = idx; idx += 1
        trim = f"atrim=0:{float(max_dur):.3f},asetpts=PTS-STARTPTS," if max_dur else ""
        fade = f"afade=t=out:st={max(0.05, float(max_dur) - 0.18):.3f}:d=0.18," if max_dur else ""
        lbl = f"[sfx_{i}]"
        fp.append(
            f"[{s_idx}:a]{trim}aformat=sample_rates=48000:channel_layouts=stereo,"
            f"aecho=0.8:0.88:38|64:0.12|0.08,extrastereo=m=1.2,"
            f"{fade}volume={vol:.3f},adelay={t_ms}|{t_ms}{lbl}"
        )
        mix_labels.append(lbl)

    fp.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=0:normalize=0,"
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}[out_a]"
    )

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs, "-filter_complex", ";".join(fp),
        "-map", "[out_a]", "-t", f"{eff_dur:.3f}",
        "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out_path),
    ], check=True)

    final_lufs, final_peak = measure_lufs(out_path)
    balance = {
        "out": str(out_path),
        "duration_sec": round(eff_dur, 2),
        "target_profile": target,
        "target_lufs": target_i,
        "voice_preset": voice_preset,
        "duck_preset": duck_preset,
        "voice_lufs_raw": voice_lufs,
        "voice_gain_db": voice_gain_db,
        "music_lufs_raw": music_lufs,
        "music_applied_gain_db": applied_music_db,
        "speech_to_music_gap_db": round(target_gap, 1) if (music_path and music_path.exists()) else None,
        "final_lufs": final_lufs,
        "final_true_peak_dbfs": final_peak,
        "stems": len(mix_labels),
    }
    rp = report_json or (out_path.parent / "audio_balance.json")
    rp.write_text(json.dumps(balance, indent=2), encoding="utf-8")
    print(f"CINEMA_AUDIO_OK: voice={voice_lufs}LUFS music_raw={music_lufs}LUFS gap=-{target_gap:.1f}dB final={final_lufs}LUFS peak={final_peak}dBFS -> {out_path}")
    return balance


def main() -> None:
    ap = argparse.ArgumentParser(description="Smart LUFS-measured actor voice & music auto-balance mixer.")
    ap.add_argument("--voice", required=True)
    ap.add_argument("--music", default="")
    ap.add_argument("--ambience", default="")
    ap.add_argument("--cues", default="")
    ap.add_argument("--duration", type=float, default=0.0, help="Auto-detected via ffprobe if 0")
    ap.add_argument("--target", default="social", choices=list(LOUDNESS_TARGETS.keys()))
    ap.add_argument("--voice-preset", default="natural", choices=list(VOICE_PRESETS.keys()))
    ap.add_argument("--duck-preset", default="balanced", choices=list(DUCK_PRESETS.keys()))
    ap.add_argument("--music-gap-db", type=float, default=18.0, help="How many dB quieter music sits below voice")
    ap.add_argument("--voice-gain-db", type=float, default=0.0)
    ap.add_argument("--music-gain-db", type=float, default=None, help="Manual music dB override (skips auto-measure)")
    ap.add_argument("--music-vol", type=float, default=None, help="Legacy flag ignored unless --music-gain-db omitted")
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--preview-sec", type=float, default=0.0)
    ap.add_argument("--report", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8")) if args.cues and Path(args.cues).exists() else []
    mix_cinema_bus(
        Path(args.voice), args.duration or None, Path(args.out),
        Path(args.music) if args.music else None,
        Path(args.ambience) if args.ambience else None,
        cues, args.target, args.voice_preset, args.duck_preset,
        args.music_gap_db, args.voice_gain_db, args.music_gain_db,
        args.no_denoise, preview_sec=args.preview_sec,
        report_json=Path(args.report) if args.report else None,
    )


if __name__ == "__main__":
    main()
