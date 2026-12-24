"""
Universal offline audio mixer (zero AI tokens, FFmpeg native).
Combines:
  - Clean mastered voice track (already RNNoise + LUFS processed)
  - Real CC0/royalty-free background music bed (looped, EQ-carved for voice clarity,
    sidechain-ducked smoothly whenever the speaker talks, lifted gently on end card!)
  - Real recorded foley SFX cues placed at exact timeline timestamps (in seconds)

Usage:
  python scripts/sfx_mixer.py --voice voice.wav --music music.mp3 --duration 34.6 \
      --cues cues.json --out audio_master.wav
"""
import argparse
import json
import os
import subprocess
import sys


def build_mix(voice_path, music_path, cues, duration, out_path, music_vol=0.20, music_tail_start=30.4):
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    inputs = ["-i", voice_path]
    filter_parts = []
    idx = 1

    # Voice stem: pad gently to full timeline duration so sidechain stays active to the end
    filter_parts.append(
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,apad=whole_dur={duration:.3f},asplit=2[vox_main][vox_sc]"
    )
    mix_labels = ["[vox_main]"]

    # Music bed: subtle EQ dip around 1.2–3.5 kHz so speech cuts right through cleanly,
    # fade in/out, sidechain compressed under voice, gently lifted during end card!
    if music_path and os.path.exists(music_path):
        inputs += ["-stream_loop", "-1", "-i", music_path]
        m_idx = idx
        idx += 1
        fade_out_start = max(0.5, duration - 2.0)
        # Gentle volume ramp: base level during talk, slight lift (+35%) during end card
        vol_expr = f"if(lt(t,{music_tail_start:.2f}),{music_vol:.3f},{min(0.45, music_vol * 1.65):.3f})"
        filter_parts.append(
            f"[{m_idx}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"aformat=sample_rates=48000:channel_layouts=stereo,"
            f"highpass=f=60,equalizer=f=2200:width_type=o:width=1.8:g=-4.5,"
            f"volume='{vol_expr}':eval=frame,"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start:.2f}:d=1.9[mus_raw]"
        )
        filter_parts.append(
            "[mus_raw][vox_sc]sidechaincompress=threshold=0.025:ratio=6:attack=45:release=320:level_sc=1.0[mus_duck]"
        )
        mix_labels.append("[mus_duck]")
    else:
        filter_parts.append("[vox_sc]anullsink")

    # Individual real foley SFX cues
    for i, cue in enumerate(cues or []):
        sfx_file = cue["file"]
        if not os.path.exists(sfx_file):
            print(f"WARN: Missing SFX {sfx_file}", file=sys.stderr)
            continue
        t_ms = int(round(max(0.0, float(cue["at"])) * 1000))
        vol = float(cue.get("volume", 0.28))
        max_dur = cue.get("max_duration")
        inputs += ["-i", sfx_file]
        s_idx = idx
        idx += 1
        trim = f"atrim=0:{float(max_dur):.3f},asetpts=PTS-STARTPTS," if max_dur else ""
        fade_out = f"afade=t=out:st={max(0.05, float(max_dur) - 0.18):.3f}:d=0.18," if max_dur else ""
        lbl = f"[sfx_{i}]"
        filter_parts.append(
            f"[{s_idx}:a]{trim}aformat=sample_rates=48000:channel_layouts=stereo,"
            f"{fade_out}volume={vol:.3f},adelay={t_ms}|{t_ms}{lbl}"
        )
        mix_labels.append(lbl)

    n_mix = len(mix_labels)
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=longest:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.89:attack=5:release=50[out_a]"
    )

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[out_a]",
        "-t", f"{duration:.3f}",
        "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
        out_path,
    ]
    subprocess.run(cmd, check=True)
    print(f"AUDIO_MASTER_OK: {out_path} ({os.path.getsize(out_path)} bytes, {n_mix} stems)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--music", default="")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--cues", default="")
    ap.add_argument("--music-vol", type=float, default=0.20)
    ap.add_argument("--music-tail-start", type=float, default=30.4)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cues = []
    if args.cues and os.path.exists(args.cues):
        with open(args.cues, "r", encoding="utf-8") as f:
            cues = json.load(f)

    build_mix(args.voice, args.music, cues, args.duration, args.out, args.music_vol, args.music_tail_start)


if __name__ == "__main__":
    main()
