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

3. **Run Automatically on Free Kaggle GPU (via Agent / CLI — NOT Dashboard!):**
   - Dashboard stays strictly for **uploading photos/voice/scripts & viewing outputs**.
   - **One-time Kaggle auth** (saved locally in `~/.kaggle/kaggle.json`, never in repo or Dashboard):
     ```bash
     python ovs.py avatar auth --username <kaggle_username> --key <kaggle_api_key>
     ```
   - **Automated end-to-end Kaggle run** (uploads private dataset → runs free T4 GPU notebook → polls status → downloads & extracts `scene_*.mp4` straight into `clients/<client>/01_raw_uploads/<ep>/`):
     ```bash
     python ovs.py avatar run-kaggle --client <client_slug> --episode <ep> --script <script.txt>
     ```
   - **Google Colab backup (manual browser run):** upload `ovs_avatar_<ep>_colab.ipynb` → Runtime: **T4 GPU** → run cells → download `ovs_avatar_clips.zip`.

4. **Import & Finish in Open Video Studio:**
   - Unzip generated `scene_*.mp4` clips into `clients/<client>/01_raw_uploads/<ep>/`.
   - Plan & edit normally (`python ovs.py plan`, `blueprint` / `produce`, `ai-tell-check`).
   - Follow the **Anti-AI Rhythm:** max `4–6s` unbroken avatar shots, mix with B-roll & motion callouts, match room-tone audio and background lighting (`ovs.py color-match`).
