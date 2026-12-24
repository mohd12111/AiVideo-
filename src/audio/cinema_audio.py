#!/usr/bin/env python3
"""
4-Stem Hollywood Cinema Audio Bus Mixer (zero AI tokens, FFmpeg native).
Layers 4 distinct acoustic stems so cuts never feel dry or digital:
  1. Dialogue  — highpass, gentle EQ presence, compression, sidechain key
  2. Ambience  — continuous soft room tone / atmosphere killing dead silence
  3. Score     — mud/vocal pocket EQ carved (250 Hz & 2.4 kHz), ducked under voice, end swell
  4. Foley/SFX — subtle stereo widening + light room reverb glue so SFX sit in real space

Loudness target presets:
  social (-14 LUFS) | youtube (-14 LUFS) | podcast (-16 LUFS) | cinema (-24 LUFS)

Usage:
  python ovs.py cinema-mix --voice voice.wav --music score.mp3 --ambience room.wav \
      --cues cues.json --duration 30 --target social --out master.wav
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

LOUDNESS_TARGETS = {
    "social":  (-14.0, -1.2, 6.0),
    "youtube": (-14.0, -1.2, 7.0),
    "podcast": (-16.0, -1.5, 6.0),
    "cinema":  (-24.0, -2.0, 12.0),
}


def mix_cinema_bus(
    voice_path: Path,
    duration: float,
    out_path: Path,
    music_path: Path | None = None,
    ambience_path: Path | None = None,
    cues: list[dict] | None = None,
    target: str = "social",
    music_vol: float = 0.20,
    amb_vol: float = 0.08,
    tail_lift_sec: float = 3.5,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    target_i, target_tp, target_lra = LOUDNESS_TARGETS.get(target, LOUDNESS_TARGETS["social"])

    inputs: list[str] = ["-i", str(voice_path)]
    fp: list[str] = []
    idx = 1
    mix_labels: list[str] = []

    # 1. Dialogue stem
    fp.append(
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"highpass=f=75,equalizer=f=3200:width_type=o:width=1.2:g=1.8,"
        f"acompressor=threshold=-20dB:ratio=2.8:attack=12:release=140,"
        f"apad=whole_dur={duration:.3f},asplit=2[vox_main][vox_sc]"
    )
    mix_labels.append("[vox_main]")

    # 2. Continuous ambience / room-tone bed (or whisper-soft filtered pink noise fallback)
    if ambience_path and ambience_path.exists():
        inputs += ["-stream_loop", "-1", "-i", str(ambience_path)]
        a_idx = idx
        idx += 1
        fp.append(
            f"[{a_idx}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"lowpass=f=4500,highpass=f=90,volume={amb_vol:.3f},"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.4, duration - 1.2):.2f}:d=1.2[amb]"
        )
        mix_labels.append("[amb]")
    else:
        # Subtle warm studio floor tone (-52 dB) so edits never drop to sterile digital zero
        fp.append(
            f"anoisesrc=c=pink:r=48000:d={duration:.3f}:a=0.0025,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"bandpass=f=320:width_type=o:width=2.5[amb]"
        )
        mix_labels.append("[amb]")

    # 3. Score stem (EQ vocal pocket + sidechain duck + end swell)
    if music_path and music_path.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music_path)]
        m_idx = idx
        idx += 1
        tail_st = max(0.5, duration - tail_lift_sec)
        fade_st = max(0.5, duration - 2.0)
        vol_expr = f"if(lt(t,{tail_st:.2f}),{music_vol:.3f},{min(0.48, music_vol * 1.65):.3f})"
        fp.append(
            f"[{m_idx}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"highpass=f=55,equalizer=f=260:width_type=o:width=1.4:g=-2.5,"
            f"equalizer=f=2400:width_type=o:width=1.8:g=-4.5,"
            f"volume='{vol_expr}':eval=frame,"
            f"afade=t=in:st=0:d=0.7,afade=t=out:st={fade_st:.2f}:d=1.9[mus_pre]"
        )
        fp.append("[mus_pre][vox_sc]sidechaincompress=threshold=0.025:ratio=6:attack=40:release=320[mus_duck]")
        mix_labels.append("[mus_duck]")
    else:
        fp.append("[vox_sc]anullsink")

    # 4. Foley & impact SFX stem with subtle stereo width + light plate reverb glue
    for i, cue in enumerate(cues or []):
        sf = Path(cue["file"])
        if not sf.exists():
            print(f"WARN: Missing SFX {sf}", file=sys.stderr)
            continue
        t_ms = int(round(max(0.0, float(cue["at"])) * 1000))
        vol = float(cue.get("volume", 0.24))
        max_dur = cue.get("max_duration")
        inputs += ["-i", str(sf)]
        s_idx = idx
        idx += 1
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
        "-map", "[out_a]", "-t", f"{duration:.3f}",
        "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out_path),
    ], check=True)
    print(f"CINEMA_AUDIO_OK: {out_path} ({len(mix_labels)} stems, target={target} {target_i} LUFS)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--music", default="")
    ap.add_argument("--ambience", default="")
    ap.add_argument("--cues", default="")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--target", default="social", choices=list(LOUDNESS_TARGETS.keys()))
    ap.add_argument("--music-vol", type=float, default=0.20)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8")) if args.cues and Path(args.cues).exists() else []
    mix_cinema_bus(
        Path(args.voice), args.duration, Path(args.out),
        Path(args.music) if args.music else None,
        Path(args.ambience) if args.ambience else None,
        cues, args.target, args.music_vol,
    )


if __name__ == "__main__":
    main()
