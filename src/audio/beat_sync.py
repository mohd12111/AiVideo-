"""
Universal beat & tempo analyzer (zero AI tokens, librosa CPU-native).
Reads any music file (MP3/WAV/M4A) and outputs exact BPM + beat timestamps JSON
so cuts, punch-ins, and transitions can snap right onto the music beat.

Usage:
  python scripts/beat_sync.py --audio track.mp3 --duration 35 --out beats.json
"""
import argparse
import json
import os
import sys


def analyze_beats(audio_path, duration=None, out_json=None):
    try:
        import librosa
    except ImportError:
        print("ERROR: Optional package 'librosa' is not installed. Run: pip install -r requirements-audio.txt", file=sys.stderr)
        sys.exit(1)
    import numpy as np

    y, sr = librosa.load(audio_path, sr=22050, mono=True, duration=duration)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    bpm = float(np.atleast_1d(tempo)[0])
    beat_times = [round(float(t), 3) for t in librosa.frames_to_time(beat_frames, sr=sr)]

    # Onset strength peaks for strong accent hits / risers
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    peaks = librosa.util.peak_pick(onset_env, pre_max=6, post_max=6, pre_avg=10, post_avg=10, delta=0.5, wait=12)
    accent_times = [round(float(t), 3) for t in librosa.frames_to_time(peaks, sr=sr)]

    result = {
        "source": audio_path,
        "duration_sec": round(float(len(y) / sr), 3),
        "bpm": round(bpm, 2),
        "beat_count": len(beat_times),
        "beats": beat_times,
        "strong_accents": accent_times[:60],
    }
    if out_json:
        os.makedirs(os.path.dirname(out_json) or ".", exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
    print(f"BEAT_SYNC_OK: {bpm:.1f} BPM, {len(beat_times)} beats -> {out_json or 'stdout'}")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    analyze_beats(args.audio, args.duration, args.out)


if __name__ == "__main__":
    main()
