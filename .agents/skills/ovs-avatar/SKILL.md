---
name: ovs-avatar
description: Free Cloud GPU AI Avatar workflow (Kaggle 2x T4 & Google Colab T4, zero local models) for Open Video Studio. Turns uploaded photos + voice + script into directed full-body, hand, leg, lip-sync & emotional acting clips (laugh, cry, pause, serious, surprise).
---

# Open Video Studio — Free Cloud GPU Avatar Skill (`ovs-avatar`)

Use this skill inside **Antigravity, VS Code, Codex, Cursor, or Claude Code** when the user wants to create an AI avatar video from their **photos + voice + script** with **$0 paid APIs** and **zero offline models downloaded to their PC**.

## Privacy Rule (Mandatory)
- Personal **photos, voice samples, and generated avatar clips** stay strictly inside `clients/<client>/assets/avatar/` (gitignored).
- **Never** commit media files or private Kaggle datasets to GitHub.

## Exact End-to-End Workflow
1. **Check Avatar Pack:**
   ```bash
   python ovs.py avatar pack --client <client_slug>
   ```
   *(User uploads 1–5 clear photos + 1 clean 30–90s voice recording via the Dashboard **`Avatar`** tab or directly into `clients/<client>/assets/avatar/{photos,voice}/`.)*

2. **Direct Script Emotions & Motions + Build Free Kaggle & Colab Notebooks:**
   ```bash
   python ovs.py avatar notebook --client <client_slug> --episode <ep> --script <script.txt> --platform both
   ```
   - Supported inline tags (auto-detected too!):
     - **Face Emotions:** `[laugh]`, `[cry]`, `[smile]`, `[serious]`, `[surprise]`, `[excited]`, `[thinking]`
     - **Pauses:** `[pause 0.8s]`, `[pause 1.5s]`
     - **Hands:** `[wave]`, `[open_palm]`, `[point]`, `[count_1_2_3]`, `[chest_touch]`, `[shrug]`, `[rest]`
     - **Body / Legs:** `[walk_in]`, `[walk]`, `[step_forward]`, `[weight_shift]`, `[sit_talk]`, `[stand_still]`

3. **Run on Free Cloud GPU (Zero Local Downloads):**
   - **Kaggle (recommended — 30 free GPU hrs/week, 2× T4 16 GB):**
     1. Create a **Private Dataset** on Kaggle with your `photos/` and `voice/`.
     2. Upload `ovs_avatar_<ep>_kaggle.ipynb` → Settings → Accelerator: **GPU T4 ×2**, Internet: **On**.
     3. Run cells → download `ovs_avatar_clips.zip` from the **Output** tab.
   - **Google Colab (Free T4 16 GB):**
     1. Upload `ovs_avatar_<ep>_colab.ipynb` → Runtime → Change runtime type → **T4 GPU**.
     2. Run cells → upload photos/voice when prompted → auto-downloads `ovs_avatar_clips.zip`.

4. **Import & Finish in Open Video Studio:**
   - Unzip generated `scene_*.mp4` clips into `clients/<client>/01_raw_uploads/<ep>/`.
   - Plan & edit normally (`python ovs.py plan`, `blueprint` / `produce`, `ai-tell-check`).
   - Follow the **Anti-AI Rhythm:** max `4–6s` unbroken avatar shots, mix with B-roll & motion callouts, match room-tone audio and background lighting (`ovs.py color-match`).
