---
name: cinematic-color-film-look
description: Color grade footage and apply authentic film emulation so videos look shot on real cinema cameras instead of raw phone video or plastic AI renders. Use whenever the user asks to color grade, apply a LUT, match exposure or white balance across clips, add subtle film grain or halation, fix flat/washed-out or over-saturated AI colors, or create a specific visual mood (warm commercial, Kodak print, moody documentary, cool industrial).
---

# Cinematic Color & Film Look

Keep grades restrained: **Correct -> Match -> Stylize**. Protect skin tones first, match shots second, stylize third.

## Steps

1. **Inspect exposure & color** via `signalstats` before grading.
2. **Primary correction**: Lift crushed shadows slightly (`0.02-0.04`) and roll off harsh digital highlights (`0.94-0.97`).
3. **Blend `.cube` LUTs at 45-70% intensity** using FFmpeg `split` + `lut3d` + `blend` so skin tones stay natural.
4. **Subtle film texture**: Optional light luma-only grain (`noise=alls=4:allf=t+u`) and gentle vignette (`vignette=PI/5`).
5. **Visual before/after check**: Always generate and inspect a side-by-side comparison frame before exporting.
