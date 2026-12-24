#!/usr/bin/env python3
"""
Central High-Quality / Zero-Blur Encoding Standards (Open Video Studio v3.1).
Single source of truth imported by all media, ad, and mastering scripts so NO module
ever sneaks in low-bitrate `-preset veryfast -crf 19` multi-generation blur!
"""
from __future__ import annotations

# Near-lossless intermediate mezzanine (used between pipeline steps; zero compounding blur)
MEZZANINE_H264 = [
    "-c:v", "libx264", "-preset", "fast", "-crf", "10",
    "-pix_fmt", "yuv420p", "-bf", "0", "-g", "15",
]

MEZZANINE_PRORES = [
    "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
]

# Crisp final delivery masters (high bitrate floor, zero mushy shadows)
FINAL_H264_HQ = [
    "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14",
    "-bf", "2", "-g", "60", "-pix_fmt", "yuv420p",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-movflags", "+faststart",
]

FINAL_HEVC10_HQ = [
    "-c:v", "libx265", "-preset", "medium", "-crf", "15",
    "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-movflags", "+faststart",
]

FINAL_AV1_HQ = [
    "-c:v", "libsvtav1", "-preset", "5", "-crf", "20",
    "-pix_fmt", "yuv420p10le",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-movflags", "+faststart",
]

# Target bitrates (Mbps) for hardware/CBR encoders: (30p, 60p)
TARGET_BITRATE_MBPS = {
    "720p":  (8, 12),
    "1080p": (18, 26),
    "1440p": (32, 48),
    "2k":    (32, 48),
    "4k":    (55, 82),
    "2160p": (55, 82),
    "8k":    (130, 190),
    "4320p": (130, 190),
}
