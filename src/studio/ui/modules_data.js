// Complete bundled catalog of ALL 51 Open Video Studio backend modules.
// Allows opening index.html directly (even offline via file://) to inspect every module!
window.OVS_MODULES = [
  // Core & Brain
  { id: "doctor", cat: "System", view: "system", title: "System Health Doctor", desc: "Checks FFmpeg, Python, Node, HyperFrames, Blender, GPU encoders & CC0 models.", dep: "core" },
  { id: "download", cat: "System", view: "system", title: "Asset Downloader", desc: "Fetches free CC0 RNNoise, YuNet face detector & 2K studio HDRIs.", dep: "core" },
  { id: "edit", cat: "Auto Edit", view: "edit", title: "One-Click Resumable Edit", desc: "Runs merge, captions, face-safe, mix, clarity polish & EDL export end-to-end.", dep: "core" },
  { id: "understand", cat: "Auto Edit", view: "edit", title: "Video & Content Brain", desc: "Classifies 10 Video Types + 10 Content Types using local OpenCV signals.", dep: "core" },
  { id: "script-plan", cat: "Auto Edit", view: "edit", title: "Script Beat Analyzer", desc: "Segments Hook/Problem/Demo/Proof/Offer/CTA, flags weak hooks & matches B-roll.", dep: "core" },
  { id: "story-edit", cat: "Auto Edit", view: "edit", title: "Autonomous Story Editor", desc: "Removes duplicate takes (keeps 4K first), flags boring spans & builds 10-style EDLs.", dep: "core" },
  { id: "direct", cat: "Home", view: "home", title: "Prompt Director", desc: "Turns plain English ('Netflix documentary') into camera, LUT, pacing, caption & SFX plan.", dep: "core" },
  { id: "cine-score", cat: "Media", view: "media", title: "Cinematography Score (0-100)", desc: "Grades Lighting, Exposure, Composition, Thirds, Headroom, Eye Line, Color, Focus & Shake.", dep: "core" },
  { id: "learn", cat: "System", view: "system", title: "Self-Learn & Update Check", desc: "Saves approved client style memory locally & checks tool updates safely.", dep: "core" },
  { id: "qa", cat: "Quality", view: "quality", title: "Automated QA Gate", desc: "Verifies loudness, true peak, freezes, CPS & sharpness retention + BEFORE_AFTER_CLARITY.png.", dep: "core" },
  { id: "audit-source", cat: "Media", view: "media", title: "Pre-Edit Source Audit", desc: "Checks resolution, bitrate, FPS, sharpness & safe zoom ceiling before editing.", dep: "core" },
  { id: "trace-quality", cat: "Quality", view: "quality", title: "Softness Stage Tracer", desc: "Compares raw -> merged -> final to pinpoint exact stage where sharpness drops.", dep: "core" },
  { id: "vmaf", cat: "Quality", view: "quality", title: "VMAF / SSIM / PSNR Score", desc: "Objective FFmpeg perceptual quality comparison against reference source.", dep: "core" },
  { id: "studio", cat: "System", view: "system", title: "Local Web Studio App", desc: "Launches this desktop-grade local app server on 127.0.0.1:8765.", dep: "core" },
  { id: "test", cat: "System", view: "system", title: "Automated Smoke Test", desc: "Runs syntax & synthetic end-to-end tests across core editing flows.", dep: "core" },
  { id: "hygiene", cat: "System", view: "system", title: "Git Privacy & Leak Scanner", desc: "Verifies zero private client files, binaries, secrets or drive leaks in Git.", dep: "core" },

  // Media & Motion
  { id: "merge", cat: "Auto Edit", view: "edit", title: "Smart Clip Merger", desc: "Sorts raw clips 1->2->3 naturally, preserves native/4K & FPS, grain 0 default.", dep: "core" },
  { id: "export-master", cat: "Quality", view: "quality", title: "4K/8K 60p Master Export", desc: "Auto-probes NVENC, VideoToolbox, QSV, AMF or libx264/HEVC 10-bit/AV1/ProRes.", dep: "core" },
  { id: "actor-restore", cat: "Quality", view: "quality", title: "Zoom-Safe Actor Restore", desc: "YuNet face-masked luma sharpening + chroma de-block + zoomed Before/After PNG.", dep: "core" },
  { id: "color-match", cat: "Creative", view: "creative", title: "Shot-to-Shot Color Match", desc: "LAB statistical color transfer so mixed cameras match seamlessly.", dep: "core" },
  { id: "film-look", cat: "Creative", view: "creative", title: "35mm Film Look & LUTs", desc: "Applies 8 original .cube LUTs with optional tunable optical halation & bloom.", dep: "core" },
  { id: "scopes", cat: "Quality", view: "quality", title: "Waveform / Vectorscope QC", desc: "Generates broadcast Waveform, Vectorscope & RGB Parade proof PNG.", dep: "core" },
  { id: "speed-ramp", cat: "Auto Edit", view: "edit", title: "Optical-Flow Speed Ramp", desc: "Smooth cinematic slow-motion & speed ramps with audio pitch handling.", dep: "core" },
  { id: "animate", cat: "Creative", view: "creative", title: "Camera Motion FX", desc: "8 safe 4K moves: slow_push, slow_pull, pan, beat_punch, micro_drift, ken_burns_4k.", dep: "core" },
  { id: "camera-op", cat: "Auto Edit", view: "edit", title: "Auto Camera Operator", desc: "Smooth YuNet face/multi-subject/object tracking & 16:9->9:16 Shorts reframe.", dep: "core" },
  { id: "transition", cat: "Creative", view: "creative", title: "18 4K/60p Transitions", desc: "Audio-preserving xfade joins (whip, dissolve, zoom, burn) + optional -22dB SFX.", dep: "core" },
  { id: "polish", cat: "Quality", view: "quality", title: "Clarity & Exposure Polish", desc: "Gentle CAS clarity, auto-exposure shadow lift, RNNoise, LUT & -14 LUFS pass.", dep: "core" },
  { id: "cutout", cat: "Media", view: "media", title: "Background Cutout (rembg)", desc: "Removes product/subject background cleanly offline into transparent PNG.", dep: "rembg" },
  { id: "edl", cat: "Auto Edit", view: "edit", title: "EDL / OTIO Timeline Export", desc: "Exports universal CMX 3600 .edl for Kdenlive, DaVinci Resolve & Premiere.", dep: "core" },
  { id: "proxy", cat: "Media", view: "media", title: "720p Edit Proxy Generator", desc: "Fast hardware-accelerated edit proxies for heavy 4K camera shoots.", dep: "core" },

  // Audio
  { id: "transcribe", cat: "Creative", view: "creative", title: "Offline Transcriber", desc: "Word-level timestamps via local faster-whisper (SRT, ASS & JSON).", dep: "faster_whisper" },
  { id: "beats", cat: "Audio", view: "audio", title: "Beat & Tempo Sync", desc: "Detects exact music BPM & accent beats via librosa for synced cuts.", dep: "librosa" },
  { id: "mix", cat: "Audio", view: "audio", title: "Simple Voice + SFX Mixer", desc: "Combines voice, ducked music bed & timestamped foley SFX cues.", dep: "core" },
  { id: "cinema-mix", cat: "Audio", view: "audio", title: "Smart LUFS Auto-Balance", desc: "Measures voice & music LUFS first; holds -18 dB gap + outro swell.", dep: "core" },
  { id: "audio-repair", cat: "Audio", view: "audio", title: "Audio Repair Studio", desc: "Auto-fixes fan, AC, 50/60Hz hum, wind, traffic, keyboard, clicks & mild echo.", dep: "core" },
  { id: "trim-silence", cat: "Auto Edit", view: "edit", title: "Silence & Filler Trimmer", desc: "Cuts dead pauses & optional 'um/uh/aaa' filler words preserving 4K & FPS.", dep: "core" },

  // Graphics
  { id: "captions", cat: "Creative", view: "creative", title: "8 Modern 4K Caption Styles", desc: "Frameless, cinema, bold creator, karaoke, mono, split, typewriter & stacked.", dep: "core" },
  { id: "element", cat: "Creative", view: "creative", title: "12 Reusable 4K Elements", desc: "Callout pin, chapter pill, lower third, spec strip, stat counter, progress bar & more.", dep: "core" },
  { id: "preview-styles", cat: "Creative", view: "creative", title: "Client Style Gallery PNG", desc: "Renders all 8 caption styles + 4 elements on real client footage for 10s approval.", dep: "core" },
  { id: "face-safe", cat: "Creative", view: "creative", title: "YuNet Face-Safe Zones", desc: "Detects speaker head/eye bounds so titles & captions never hide the face.", dep: "core" },
  { id: "parallax", cat: "Creative", view: "creative", title: "2.5D Parallax Depth (4K)", desc: "Apple Keynote text-behind-subject animation with 3 camera depth curves.", dep: "core" },

  // Ads
  { id: "ad-analyze", cat: "Ads", view: "ads", title: "Ad Asset & Brand Analyzer", desc: "Extracts dominant logo/product colors, ranks sharpness & picks hero hook shot.", dep: "core" },
  { id: "ad-make", cat: "Ads", view: "ads", title: "4K Converting Ads Builder", desc: "Strict zero-fabricated-claims builder, 5 blueprints, copy preview & A/B multi-format.", dep: "core" },

  // Agency & Delivery
  { id: "client", cat: "Deliver", view: "deliver", title: "Client Brand Kits", desc: "Creates isolated clients/<slug>/ layout with saved colors, logos, LUT & CTA.", dep: "core" },
  { id: "draft-review", cat: "Deliver", view: "deliver", title: "Watermarked Review Draft", desc: "Adds subtle APPROVAL COPY watermark + burned-in HH:MM:SS:FF timecode.", dep: "core" },
  { id: "safezone", cat: "Deliver", view: "deliver", title: "Reels / TikTok Safe-Zone Proof", desc: "Overlays platform UI danger zones onto 9:16 exports to verify text safety.", dep: "core" },
  { id: "thumbnail", cat: "Deliver", view: "deliver", title: "Best Episode Thumbnails (v2)", desc: "Picks top 3 face-scored moments -> 3 styles (16:9, 9:16, 1:1) + THUMBNAIL_SHEET.png.", dep: "core" },
  { id: "revisions", cat: "Deliver", view: "deliver", title: "Timecoded Revision Tracker", desc: "Tracks client feedback checklist across v1 -> v2 -> FINAL.", dep: "core" },
  { id: "license-manifest", cat: "Deliver", view: "deliver", title: "Asset License Manifest", desc: "Documents all CC0/MIT/BSD tools & assets used for commercial handover.", dep: "core" },
  { id: "project-sheet", cat: "Deliver", view: "deliver", title: "Client Project Summary", desc: "Clean handover sheet with specs, loudness, deliverables & notes.", dep: "core" },
  { id: "deliver", cat: "Deliver", view: "deliver", title: "One-Click Delivery Pack ZIP", desc: "Bundles final 4K MP4, thumbnails, safe-zone proof, QA report & license manifest.", dep: "core" }
];
