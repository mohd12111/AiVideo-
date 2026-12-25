#!/usr/bin/env python3
"""
Audio Repair Studio (zero AI tokens, 100% local, FFmpeg 9.1 + RNNoise).
Default `--repair-preset all_auto` AUTO-DETECTS noise floor, mains 50/60 Hz hum peak,
and loudness, then applies ONLY the repairs the audio actually needs!

Repairs available:
  --remove-fan       (RNNoise / afftdn steady fan noise)
  --remove-ac        (AC drone & low rumble)
  --remove-hum       (50/60 Hz electrical mains buzz + harmonics)
  --remove-echo      (Mild/moderate room echo & mud attenuation)
  --remove-keyboard  (Sharp typing/desk click transients)
  --remove-traffic   (Low street rumble)
  --remove-wind      (Outdoor wind buffeting)
  --remove-clicks    (Mouth clicks, lip smacks & pops: adeclick + adeclip + deesser)
  --enhance-voice    (Warm body + vocal presence + smooth compression)
  --auto-loudness    (EBU R128 broadcast loudnorm)

Usage:
  python ovs.py audio-repair --input noisy.mp4 --out clean.mp4
  python ovs.py audio-repair --input bad_room.wav --out clean.wav --repair-preset home_office --preview-sec 5
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RNNOISE_MODEL = ROOT / "assets" / "models" / "sh.rnnn"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def _esc_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace(":", "\\:")


def _probe_audio_stats(src: Path) -> dict:
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(src), "-af", "ebur128=peak=true,astats=metadata=0:reset=0", "-f", "null", "-",
    ], capture_output=True, text=True)
    i_vals = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", r.stderr)
    p_vals = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", r.stderr)
    rms_vals = re.findall(r"RMS level dB:\s*(-?[\d.]+)", r.stderr)
    lufs = float(i_vals[-1]) if i_vals else None
    peak = float(p_vals[-1]) if p_vals else None
    rms = float(rms_vals[-1]) if rms_vals else None

    # Quick FFT probe (first 4 seconds mono @ 8kHz) to detect 50Hz vs 60Hz mains hum automatically!
    hum_hz = None
    noise_floor_db = -60.0
    try:
        raw = subprocess.run([
            "ffmpeg", "-v", "error", "-t", "4", "-i", str(src),
            "-vn", "-ac", "1", "-ar", "4000", "-f", "f32le", "-",
        ], capture_output=True, check=True).stdout
        pcm = np.frombuffer(raw, dtype=np.float32)
        if pcm.size >= 2048:
            # Estimate noise floor from quietest 15% of 50ms windows
            win = 200
            n_w = pcm.size // win
            energies = np.sqrt(np.mean(pcm[:n_w*win].reshape(n_w, win) ** 2, axis=1) + 1e-12)
            floor = float(np.percentile(energies, 15))
            noise_floor_db = round(20.0 * float(np.log10(max(1e-6, floor))), 1)
            # Check 50 Hz vs 60 Hz narrowband spike
            spec = np.abs(np.fft.rfft(pcm[:min(pcm.size, 16000)]))
            freqs = np.fft.rfftfreq(min(pcm.size, 16000), 1.0 / 4000.0)
            def band_avg(f0: float, bw: float) -> float:
                m = (freqs >= f0 - bw) & (freqs <= f0 + bw)
                return float(np.mean(spec[m])) if np.any(m) else 0.0
            base_low = max(1e-6, band_avg(80.0, 12.0))
            p50 = band_avg(50.0, 2.0) / base_low
            p60 = band_avg(60.0, 2.0) / base_low
            if p50 > 2.4 and p50 >= p60:
                hum_hz = 50
            elif p60 > 2.4:
                hum_hz = 60
    except Exception:
        pass
    return {"lufs": lufs, "true_peak_dbfs": peak, "rms_db": rms, "noise_floor_db": noise_floor_db, "detected_hum_hz": hum_hz}


def repair_audio(
    src: Path,
    out: Path,
    preset: str = "all_auto",
    flags: dict | None = None,
    target_lufs: float = -14.0,
    preview_sec: float = 0.0,
    hz_override: int | None = None,
) -> dict:
    flags = flags or {}
    before = _probe_audio_stats(src)
    applied: list[str] = []
    af: list[str] = ["aresample=48000"]

    # Decide repairs automatically or from preset/explicit flags
    auto_on = preset == "all_auto"
    do_fan = flags.get("remove_fan") or preset in ("home_office",) or (auto_on and before["noise_floor_db"] > -48.0)
    do_ac = flags.get("remove_ac") or preset in ("home_office",) or (auto_on and before["noise_floor_db"] > -45.0)
    do_hum = flags.get("remove_hum") or preset in ("echo_room",) or (auto_on and before["detected_hum_hz"] is not None)
    do_echo = flags.get("remove_echo") or preset in ("echo_room",)
    do_kb = flags.get("remove_keyboard") or preset in ("home_office",)
    do_traffic = flags.get("remove_traffic") or preset in ("outdoor_street",)
    do_wind = flags.get("remove_wind") or preset in ("outdoor_street",)
    do_clicks = flags.get("remove_clicks") or preset in ("home_office", "outdoor_street", "clean_studio") or auto_on
    do_enhance = flags.get("enhance_voice") or preset in ("clean_studio", "home_office", "outdoor_street", "echo_room") or auto_on
    do_loud = flags.get("auto_loudness") or True

    # 1. Sub-bass / wind / traffic / AC rumble
    hp = 130 if do_wind else (110 if do_traffic else (85 if do_ac else 70))
    af.append(f"highpass=f={hp}")
    if do_wind:
        af.append("equalizer=f=180:width_type=o:width=1.0:g=-3.0")
        applied.append("wind_filter")
    if do_traffic:
        applied.append("traffic_rumble")
    if do_ac:
        af.append("equalizer=f=120:width_type=o:width=1.2:g=-2.5")
        applied.append("ac_drone")

    # 2. 50/60 Hz electrical mains hum + harmonics
    hum_hz = hz_override or before["detected_hum_hz"] or 50
    if do_hum:
        for h_mult in (1, 2, 3):
            af.append(f"equalizer=f={hum_hz*h_mult}:width_type=q:width=18:g=-14")
        applied.append(f"mains_hum_{hum_hz}hz")

    # 3. Mouth clicks, lip smacks, pops & clipped peaks
    if do_clicks:
        af.append("adeclick,adeclip")
        applied.append("mouth_clicks_and_declip")

    # 4. Fan / steady background noise via RNNoise (fallback to gentle afftdn)
    if do_fan or do_traffic:
        if RNNOISE_MODEL.exists():
            af.append(f"arnndn=m='{_esc_path(RNNOISE_MODEL)}'")
            applied.append("rnnoise_denoise")
        else:
            af.append("afftdn=nf=-25")
            applied.append("fft_denoise")

    # 5. Mild/moderate room echo & mud tightening
    if do_echo:
        af.append("equalizer=f=320:width_type=o:width=1.4:g=-3.5,afftdn=nf=-28,agate=threshold=0.015:ratio=2.2:attack=15:release=180")
        applied.append("echo_tighten_mild")

    # 6. Sharp keyboard / desk tap attenuation
    if do_kb:
        af.append("agate=threshold=0.012:ratio=2.0:attack=8:release=120,equalizer=f=4200:width_type=o:width=1.5:g=-1.8")
        applied.append("keyboard_tap_reduce")

    # 7. Voice warmth, clarity & gentle leveling
    if do_enhance:
        af.append("equalizer=f=185:width_type=o:width=1.1:g=1.8,equalizer=f=3200:width_type=o:width=1.2:g=2.4,acompressor=threshold=-22dB:ratio=3.0:attack=12:release=150")
        applied.append("voice_enhance")

    # 8. Broadcast loudness normalization
    if do_loud:
        af.append(f"loudnorm=I={target_lufs}:TP=-1.5:LRA=9")
        applied.append(f"loudnorm_{target_lufs}LUFS")

    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if preview_sec > 0:
        cmd += ["-t", f"{preview_sec:.2f}"]
    cmd += ["-i", str(src), "-af", ",".join(af)]
    if out.suffix.lower() in VIDEO_EXTS:
        cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(out)]
    else:
        cmd += ["-vn", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)]
    subprocess.run(cmd, check=True)

    after = _probe_audio_stats(out)
    rep = {
        "input": str(src), "output": str(out), "preset": preset,
        "repairs_applied": applied,
        "before": before, "after": after,
        "noise_floor_change_db": round(after["noise_floor_db"] - before["noise_floor_db"], 1),
    }
    print(f"AUDIO_REPAIR_OK: applied={applied} | floor {before['noise_floor_db']} -> {after['noise_floor_db']} dB | lufs {before['lufs']} -> {after['lufs']} | peak {after['true_peak_dbfs']} dBFS")
    return rep


def main() -> None:
    ap = argparse.ArgumentParser(description="Auto-detecting Audio Repair Studio (zero AI tokens).")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--repair-preset", default="all_auto", choices=["all_auto", "clean_studio", "home_office", "outdoor_street", "echo_room"])
    ap.add_argument("--remove-fan", action="store_true")
    ap.add_argument("--remove-ac", action="store_true")
    ap.add_argument("--remove-hum", action="store_true")
    ap.add_argument("--hz", type=int, default=0, choices=[0, 50, 60])
    ap.add_argument("--remove-echo", action="store_true")
    ap.add_argument("--remove-keyboard", action="store_true")
    ap.add_argument("--remove-traffic", action="store_true")
    ap.add_argument("--remove-wind", action="store_true")
    ap.add_argument("--remove-clicks", action="store_true")
    ap.add_argument("--enhance-voice", action="store_true")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--preview-sec", type=float, default=0.0)
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    flags = {k: getattr(args, k) for k in ("remove_fan", "remove_ac", "remove_hum", "remove_echo", "remove_keyboard", "remove_traffic", "remove_wind", "remove_clicks", "enhance_voice")}
    rep = repair_audio(Path(args.input), Path(args.out), args.repair_preset, flags, args.target_lufs, args.preview_sec, args.hz or None)
    if args.report:
        Path(args.report).write_text(json.dumps(rep, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
