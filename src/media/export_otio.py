#!/usr/bin/env python3
"""
Editable Timeline Exporter (.otio + universal CMX 3600 .edl)
Exports any analyzed 01_raw_uploads/<video_folder>/ batch into real editable timelines
that open directly inside DaVinci Resolve, Kdenlive, Premiere Pro, or Final Cut.

Zero AI tokens — pure deterministic Python.

Usage:
  python scripts/export_otio.py video_01
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def tc_from_frames(frame: int, fps: int = 30) -> str:
    h, rem = divmod(max(0, frame), fps * 3600)
    m, rem = divmod(rem, fps * 60)
    s, f = divmod(rem, fps)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def export_cmx3600_edl(report: dict, out_edl: Path) -> None:
    fps = int(round(report.get("target_fps") or 30))
    title = report["video_folder"].upper().replace(" ", "_")
    lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]

    rec_frame = 0
    for idx, clip in enumerate(report.get("clips", []), 1):
        dur_frames = max(1, int(round(float(clip["duration_sec"]) * fps)))
        src_in = tc_from_frames(0, fps)
        src_out = tc_from_frames(dur_frames, fps)
        rec_in = tc_from_frames(rec_frame, fps)
        rec_out = tc_from_frames(rec_frame + dur_frames, fps)
        reel = f"AX{idx:02d}"
        lines.append(f"{idx:03d}  {reel:<8s} V     C        {src_in} {src_out} {rec_in} {rec_out}")
        lines.append(f"* FROM CLIP NAME: {clip['file']}")
        lines.append(f"* SOURCE FILE: {clip['path']}")
        if clip.get("has_audio"):
            lines.append(f"{idx:03d}  {reel:<8s} A     C        {src_in} {src_out} {rec_in} {rec_out}")
            lines.append(f"* FROM CLIP NAME: {clip['file']}")
        lines.append("")
        rec_frame += dur_frames

    out_edl.write_text("\n".join(lines), encoding="utf-8")


def export_otio_file(report: dict, out_otio: Path) -> bool:
    try:
        import opentimelineio as otio
    except ImportError:
        return False

    fps = float(report.get("target_fps") or 30.0)
    tl = otio.schema.Timeline(name=report["video_folder"])
    v_track = otio.schema.Track(name="Video 1", kind=otio.schema.TrackKind.Video)
    a_track = otio.schema.Track(name="Audio 1", kind=otio.schema.TrackKind.Audio)

    for clip in report.get("clips", []):
        dur_sec = max(0.04, float(clip["duration_sec"]))
        src_range = otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(0, fps),
            duration=otio.opentime.RationalTime(round(dur_sec * fps), fps),
        )
        media_ref = otio.schema.ExternalReference(
            target_url=Path(clip["path"]).resolve().as_uri(),
            available_range=src_range,
        )
        v_clip = otio.schema.Clip(name=clip["file"], media_reference=media_ref, source_range=src_range)
        v_track.append(v_clip)
        if clip.get("has_audio"):
            a_clip = otio.schema.Clip(name=f"{clip['file']} [audio]", media_reference=media_ref.clone(), source_range=src_range)
            a_track.append(a_clip)
        else:
            a_track.append(otio.schema.Gap(source_range=src_range))

    tl.tracks.append(v_track)
    tl.tracks.append(a_track)
    otio.adapters.write_to_file(tl, str(out_otio))
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Export analyzed project folder to .edl and .otio timeline.")
    parser.add_argument("video_folder", help="Project name, '<client>/<project>', or path to analysis_report.json")
    parser.add_argument("--client", default="", help="Client slug inside clients/")
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
    from paths import resolve_analysis_file

    report_path = resolve_analysis_file(args.video_folder, "analysis_report.json", client=args.client or None)
    if not report_path.exists():
        print(f"ERROR: Run 'python ovs.py merge {args.video_folder} --analyze-only' first (missing {report_path}).", file=sys.stderr)
        return 1

    report = json.loads(report_path.read_text(encoding="utf-8"))
    out_dir = report_path.parent
    edl_path = out_dir / f"{args.video_folder}.edl"
    otio_path = out_dir / f"{args.video_folder}.otio"

    export_cmx3600_edl(report, edl_path)
    print(f"Exported universal EDL: {edl_path}")
    if export_otio_file(report, otio_path):
        print(f"Exported OpenTimelineIO: {otio_path}")
    else:
        print("Note: opentimelineio Python package not installed; universal .edl exported cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
