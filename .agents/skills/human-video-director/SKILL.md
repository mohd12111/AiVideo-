---
name: human-video-director
description: Direct, script, shoot-prompt, edit, and polish videos so they feel genuinely human-made rather than generic AI output. Use whenever the user asks to make a realistic or human-like video, write camera and lighting prompts for AI video generation, edit real footage with natural pacing, jump cuts, J/L cuts, punch-in zooms, B-roll, voiceover, music, or motion graphics, or says a video looks robotic or AI-generated.
---

# Human Video Director

Direct and produce videos with real-world filmmaking craft: motivated camera movement, natural lighting, human editing rhythm, layered audio, and mandatory visual QA.

## When to Use

- Generating realistic AI video clips where camera, lens, lighting, and human motion must look authentic
- Editing recorded footage for LinkedIn, Instagram Reels, YouTube Shorts, or YouTube (silence removal, jump cuts, punch-in zooms, B-roll)
- Directing multi-asset videos combining AI video clips, voiceover, music, B-roll, and motion graphics
- Fixing videos that feel robotic, flat, overly polished, or obviously AI-generated

## Steps

### 1. Lock the Story, Format, and Human Rhythm

- **Target platform and aspect ratio**: 9:16 (1080x1920) for Reels/Shorts, 16:9 (1920x1080) for YouTube/explainers, or 4:5 (1080x1350) for LinkedIn feeds.
- **First 2 seconds hook**: Open mid-action, with a visual contrast, or a direct spoken hook. Never open on a slow fade-in or a 3-second static title card.
- **Spoken cadence**: Write voiceovers the way a real person talks - short sentences, contractions, natural pauses, and zero corporate filler (140-165 WPM).
- **One visual job per beat**: Every 2-4 seconds, the frame should earn its screen time (proof, reaction, mechanism, cutaway, or emphasis).

### 2. Direct Camera, Lens, and Lighting (For AI Video Generation)

- **Shot scale and lens**: Name framing and lens feel (e.g., 50mm medium close-up with shallow depth of field, 24mm wide establishing shot, tight macro detail).
- **Motivated camera movement**: Use one restrained, physically believable move per clip (subtle handheld micro-drift, slow dolly push-in, gentle pan following hands).
- **Motivated lighting**: Anchor light to a real source (soft late-afternoon window light, warm practical lamp against cool fill, overcast daylight).
- **Human texture**: Natural skin texture, micro-expressions, subtle film grain, and realistic environmental motion.

### 3. Edit Real Footage Like a Human Editor

- **Probe first**: Inspect streams, fps, resolution, and loudness with `ffprobe` before cutting. Never overwrite originals.
- **Natural silence removal**: Trim dead air > 0.6s while keeping 150-250ms breath padding.
- **Punch-in zooms**: 108%-115% scale recentered on eyes across jump cuts or emphasis beats.
- **J-cuts and L-cuts**: Lead audio 0.2-0.4s before visual cuts or trail voiceover 0.3-0.5s over cutaways.

### 4. Layer Sound Design and Mix Audio

- **Voiceover first**: Cut visuals to real audio timestamps.
- **Loudness targets**: Dialogue -14 to -16 LUFS (peak <= -1 dBTP); music ducked to -22 to -26 LUFS under speech.
- **Room tone & subtle transitions**: Keep light ambient bed under cuts; keep whooshes/risers -18 to -24 dB below dialogue.

### 5. Anti-"AI Look" Checklist and Visual QA

- Use eased curves/springs instead of linear motion; stagger entrances by 3-6 frames.
- Run `ffprobe` / `video-qa` and visually inspect keyframes before delivering.
