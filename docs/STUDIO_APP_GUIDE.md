# Desktop Studio App Guide (`v5.0.0`)

Open **Open Video Studio** like real desktop software — **100% free, offline, zero AI tokens**:

- **Live App Mode (Recommended):** Double-click **`Start_Video_Studio.bat`** (Windows) or run `./start_studio.sh` (macOS/Linux). Opens in a frameless Edge/Chrome `--app=` window on `http://127.0.0.1:8765` with every Run, Upload, Preview & Export button live.
- **Direct `index.html` Mode:** Double-click **`index.html`** anytime to browse **all 51 required modules**, filter by category, and search (`Ctrl+K`) — auto-connects live the moment the backend starts!

## 8-Stage Auto-Produce Final Pipeline
1. **Audit & Clean Cut** — `audit-source`, dedup (keeps 4K first), optional `trim-silence`
2. **Audio Repair FIRST** — auto-probes noise floor & `50/60 Hz` hum (`all_auto`)
3. **Camera & Framing** — smooth YuNet face/subject tracking & `16:9 → 9:16` Shorts reframe
4. **Lighting, Exposure, Focus & Restore** — `cine-score`, `actor-restore`, `--fix-exposure`
5. **Understand Concept & Story** — `understand`, `story-edit`, optional Prompt Director
6. **Smart 3D & 2D Elements** — brand-matched 4K elements (Blender 3D optional)
7. **Music, Transitions & Captions** — `STYLE_GALLERY.png`, LUFS auto-balance, 8 caption styles
8. **Final 4K, Best Episode Thumbnails & QA** — `export-master`, **3 face-scored episode thumbnail styles (`16:9`, `9:16`, `1:1`) + `THUMBNAIL_SHEET.png`**, `QA_REPORT.md` + `BEFORE_AFTER_CLARITY.png`
