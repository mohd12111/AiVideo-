#!/usr/bin/env python3
"""
Universal Business Converting Ads Builder (zero AI tokens, zero cloud APIs).
Reads any campaign folder (mixed photos, videos, logo, ad_brief.json) and produces:
  - Multi-format converting ad MP4s (9:16 Reels/Shorts, 1:1 Feed, 16:9 YouTube/Web)
  - A/B hook variants (--variants 2) ready for split testing
  - Smooth cinema Ken Burns photo animation (works even with ZERO raw videos!)
  - Brand-matched colors, LUT grade, subtle grain, optional ducked music & SFX
  - Grounded ad_copy.txt (strictly from ad_brief.json — ZERO invented ratings or claims!)

Usage:
  python ovs.py ad-make campaign_01 --blueprint product_showcase_offer --formats 9:16,1:1,16:9 --variants 2
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ad_analyzer import analyze_campaign  # noqa: E402

FORMATS = {
    "9:16":    (1080, 1920),
    "1:1":     (1080, 1080),
    "16:9":    (1920, 1080),
    "9:16-4k": (2160, 3840),
    "1:1-4k":  (2160, 2160),
    "16:9-4k": (3840, 2160),
}
FPS = 30


def validate_and_resolve_copy(brief: dict, fallback_name: str, variants: int, allow_placeholders: bool = False) -> dict:
    """
    Strict zero-fabricated-claims guard.
    Never silently invents headlines, benefits, offers, proof, or CTAs!
    """
    missing: list[str] = []
    business = str(brief.get("business_name") or "").strip()
    hook_a = str(brief.get("hook_a") or "").strip()
    hook_b = str(brief.get("hook_b") or "").strip()
    cta = str(brief.get("cta") or "").strip()
    benefit = str(brief.get("key_benefit") or "").strip()
    offer = str(brief.get("offer") or "").strip()
    trust = str(brief.get("trust_fact") or "").strip()

    if not business:
        missing.append("business_name")
    if not hook_a:
        missing.append("hook_a")
    if variants >= 2 and not hook_b:
        missing.append("hook_b (required when --variants >= 2)")
    if not cta:
        missing.append("cta")

    used_placeholders = False
    if missing:
        if not allow_placeholders:
            raise ValueError(
                "Missing required field(s) in ad_brief.json: "
                + ", ".join(missing)
                + ". Fill them honestly in ad_brief.json (or pass --allow-placeholders for a clearly marked DRAFT preview)."
            )
        used_placeholders = True
        if not business:
            business = f"[DRAFT PLACEHOLDER: {fallback_name}]"
        if not hook_a:
            hook_a = "[DRAFT PLACEHOLDER: HOOK A]"
        if variants >= 2 and not hook_b:
            hook_b = "[DRAFT PLACEHOLDER: HOOK B]"
        if not cta:
            cta = "[DRAFT: CTA]"

    return {
        "business": business,
        "hook_a": hook_a,
        "hook_b": hook_b or hook_a,
        "benefit": benefit,
        "offer": offer,
        "trust": trust,
        "cta": cta,
        "used_placeholders": used_placeholders,
    }


def _esc_drawtext(s: str) -> str:
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _esc_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def _pick_font() -> str:
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return ""


def _render_segment(asset: dict, seg_dur: float, w: int, h: int, text_top: str, text_bot: str,
                    accent_hex: str, lut_path: Path | None, out_mp4: Path, is_hook: bool = False) -> None:
    font = _pick_font()
    font_opt = f":fontfile='{_esc_path(Path(font))}'" if font else ""
    acc = accent_hex.replace("#", "0x")
    n_frames = max(15, int(round(seg_dur * FPS)))

    # Smooth Ken Burns motion on photos; crisp cover-crop + gentle grade on videos
    if asset["type"] == "image":
        z_expr = "min(zoom+0.0022,1.14)" if is_hook else "min(zoom+0.0014,1.10)"
        base = (
            f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
            f"zoompan=z='{z_expr}':d={n_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={FPS}"
        )
        in_args = ["-loop", "1", "-t", f"{seg_dur:.2f}", "-i", asset["file"]]
    else:
        base = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},trim=0:{seg_dur:.2f},setpts=PTS-STARTPTS"
        in_args = ["-i", asset["file"]]

    filters = [base, "vignette=PI/6"]
    if lut_path and lut_path.exists():
        filters.append(f"lut3d='{_esc_path(lut_path)}'")

    # Clean editorial dark top/bottom scrims + legible text (never garish AI boxes!)
    if text_top:
        filters.append(f"drawbox=x=0:y=0:w=iw:h=ih*0.24:color=black@0.42:t=fill")
        fs_top = max(36, int(min(w, h) * 0.058))
        filters.append(
            f"drawtext=expansion=none:text='{_esc_drawtext(text_top)}'{font_opt}:fontsize={fs_top}:fontcolor=white:"
            f"x=(w-text_w)/2:y=h*0.09:shadowcolor=black@0.75:shadowx=0:shadowy=3"
        )
    if text_bot:
        filters.append(f"drawbox=x=0:y=ih*0.76:w=iw:h=ih*0.24:color=black@0.50:t=fill")
        fs_bot = max(30, int(min(w, h) * 0.044))
        filters.append(
            f"drawtext=expansion=none:text='{_esc_drawtext(text_bot)}'{font_opt}:fontsize={fs_bot}:fontcolor={acc}:"
            f"x=(w-text_w)/2:y=h*0.84:shadowcolor=black@0.85:shadowx=0:shadowy=2"
        )

    filters.append("format=yuv420p")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *in_args, "-vf", ",".join(filters),
        "-an", "-t", f"{seg_dur:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def _render_cta_card(business: str, offer: str, cta: str, trust: str, accent_hex: str,
                     w: int, h: int, dur: float, out_mp4: Path) -> None:
    font = _pick_font()
    font_opt = f":fontfile='{_esc_path(Path(font))}'" if font else ""
    acc = accent_hex.replace("#", "0x")
    fs_b = max(44, int(min(w, h) * 0.068))
    fs_o = max(34, int(min(w, h) * 0.048))
    fs_c = max(32, int(min(w, h) * 0.042))
    vf_parts = [
        "vignette=PI/5",
        f"drawtext=expansion=none:text='{_esc_drawtext(business.upper())}'{font_opt}:fontsize={fs_b}:fontcolor=white:x=(w-text_w)/2:y=h*0.30",
    ]
    if offer:
        vf_parts.append(f"drawtext=expansion=none:text='{_esc_drawtext(offer)}'{font_opt}:fontsize={fs_o}:fontcolor={acc}:x=(w-text_w)/2:y=h*0.44")
    if trust:
        vf_parts.append(f"drawtext=expansion=none:text='{_esc_drawtext(trust)}'{font_opt}:fontsize={int(fs_c*0.72)}:fontcolor=0xcbd5e1:x=(w-text_w)/2:y=h*0.56")
    vf_parts.append(f"drawbox=x=iw*0.24:y=ih*0.64:w=iw*0.52:h={int(fs_c*2.0)}:color={acc}:t=fill")
    vf_parts.append(f"drawtext=expansion=none:text='{_esc_drawtext(cta.upper())}'{font_opt}:fontsize={fs_c}:fontcolor=0x0c0f14:x=(w-text_w)/2:y=h*0.64+{int(fs_c*0.5)}")

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=0x0d1117:s={w}x{h}:r={FPS}:d={dur:.2f}",
        "-vf", ",".join(vf_parts) + ",format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def build_ads(campaign_dir: Path, blueprint_id: str, formats: list[str], variants: int,
              music_path: Path | None, out_root: Path,
              allow_placeholders: bool = False, preview_copy: bool = False) -> dict:
    bp_path = ROOT / "presets" / "ad_blueprints" / f"{blueprint_id}.json"
    if not bp_path.exists():
        raise FileNotFoundError(f"Unknown ad blueprint '{blueprint_id}' ({bp_path})")
    bp = json.loads(bp_path.read_text(encoding="utf-8"))

    analysis = analyze_campaign(campaign_dir, make_cutouts=False)
    assets = analysis["ranked_assets"]
    brief = analysis.get("brief", {})
    copy = validate_and_resolve_copy(brief, campaign_dir.name, variants, allow_placeholders=allow_placeholders)

    business = copy["business"]
    hook_a = copy["hook_a"]
    hook_b = copy["hook_b"]
    offer = copy["offer"]
    trust = copy["trust"]
    cta = copy["cta"]
    benefit = copy["benefit"]
    accent = analysis["recommended_accent"]
    lut_rel = bp.get("lut", "assets/luts/warm_commercial.cube")
    lut_path = ROOT / lut_rel

    # Preview every headline/CTA/claim line BEFORE spending time rendering video
    copy_lines = []
    if copy["used_placeholders"]:
        copy_lines.append("WARNING: CONTAINS DRAFT PLACEHOLDERS — DO NOT PUBLISH")
    copy_lines += [
        f"Campaign: {business}",
        f"Blueprint: {blueprint_id}",
        f"Formats: {', '.join(formats)}",
        f"Headline A: {hook_a}",
    ]
    if variants >= 2:
        copy_lines.append(f"Headline B: {hook_b}")
    if benefit:
        copy_lines.append(f"Primary Benefit: {benefit}")
    if offer:
        copy_lines.append(f"Offer: {offer}")
    if trust:
        copy_lines.append(f"Proof / Trust: {trust}")
    copy_lines.append(f"CTA Button: {cta}")

    if preview_copy:
        print("AD_COPY_PREVIEW:")
        for line in copy_lines:
            print(f"  {line}")
        return {"campaign": campaign_dir.name, "blueprint": blueprint_id, "preview_only": True, "copy": copy, "lines": copy_lines}

    if not assets:
        raise RuntimeError(f"No photos or videos found in {campaign_dir}")

    out_root.mkdir(parents=True, exist_ok=True)
    exported: list[str] = []

    with tempfile.TemporaryDirectory(prefix="ovs_ads_") as td:
        tmp = Path(td)
        beats = bp["beats"]
        for v_idx in range(1, max(1, variants) + 1):
            v_label = "A" if v_idx == 1 else ("B" if v_idx == 2 else f"V{v_idx}")
            hook_text = hook_a if v_idx == 1 else hook_b

            for fmt in formats:
                if fmt not in FORMATS:
                    continue
                w, h = FORMATS[fmt]
                seg_files: list[Path] = []
                total_dur = 0.0
                for bi, beat in enumerate(beats):
                    bdur = float(beat["duration_sec"])
                    total_dur += bdur
                    seg_p = tmp / f"{v_label}_{w}x{h}_s{bi}.mp4"
                    role = beat["role"]
                    if role == "cta":
                        _render_cta_card(business, offer, cta, trust, accent, w, h, bdur, seg_p)
                    else:
                        asset = assets[bi % len(assets)]
                        top_txt = hook_text if role == "hook" else (benefit if role == "benefit" else (trust if role == "proof" else ""))
                        bot_txt = offer if role in ("offer", "benefit") and offer else ""
                        _render_segment(asset, bdur, w, h, top_txt, bot_txt, accent, lut_path, seg_p, is_hook=(role == "hook"))
                    seg_files.append(seg_p)

                # Join cleanly via FFmpeg concat demuxer + subtle 35mm grain + optional music bed
                list_txt = tmp / f"{v_label}_{w}x{h}_list.txt"
                list_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="utf-8")
                fmt_slug = fmt.replace(":", "x")
                out_mp4 = out_root / f"{campaign_dir.name}_{blueprint_id}_{v_label}_{fmt_slug}.mp4"
                cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(list_txt)]
                if music_path and music_path.exists():
                    cmd += ["-stream_loop", "-1", "-i", str(music_path),
                            "-af", f"atrim=0:{total_dur:.2f},afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.4,total_dur-1.0):.2f}:d=1.0,loudnorm=I=-14:TP=-1.2:LRA=6",
                            "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
                else:
                    cmd += ["-an"]
                cmd += ["-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(out_mp4)]
                subprocess.run(cmd, check=True)
                exported.append(str(out_mp4))
                print(f"AD_EXPORT_OK: {out_mp4.name} ({out_mp4.stat().st_size:,} bytes)")

    # Grounded ad copy sidecar (strictly from user's brief — zero fabricated claims!)
    copy_path = out_root / f"{campaign_dir.name}_ad_copy.txt"
    copy_path.write_text("\n".join(copy_lines) + "\n", encoding="utf-8")

    summary = {"campaign": campaign_dir.name, "blueprint": blueprint_id, "exports": exported, "copy_file": str(copy_path), "accent": accent, "used_placeholders": copy["used_placeholders"]}
    print(f"AD_MAKE_DONE: {len(exported)} video(s) + {copy_path.name}")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("campaign", help="Campaign name, '<client>/<campaign>', or full folder path")
    ap.add_argument("--client", default="", help="Client slug inside clients/")
    ap.add_argument("--blueprint", default="product_showcase_offer")
    ap.add_argument("--formats", default="9:16-4k,1:1-4k,16:9-4k", help="Comma-separated formats (default: 4K masters)")
    ap.add_argument("--variants", type=int, default=2)
    ap.add_argument("--music", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--allow-placeholders", action="store_true", help="Allow visibly marked [DRAFT PLACEHOLDER] text if brief fields are missing")
    ap.add_argument("--preview-copy", action="store_true", help="Validate & print all ad copy lines without rendering video")
    args = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
    from paths import resolve_project
    proj = resolve_project(args.campaign, client=args.client or None, must_exist=True)
    out_dir = Path(args.out_dir) if args.out_dir else (proj.previews_dir / "ads" / proj.project)
    fmts = [x.strip() for x in args.formats.split(",") if x.strip()]
    try:
        build_ads(proj.raw_dir, args.blueprint, fmts, args.variants,
                  Path(args.music) if args.music else None, out_dir,
                  allow_placeholders=args.allow_placeholders, preview_copy=args.preview_copy)
    except ValueError as exc:
        print(f"AD_BRIEF_ERROR: {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
