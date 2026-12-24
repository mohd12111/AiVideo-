# Troubleshooting

- **`winget` not recognized (Windows):** Install **App Installer** from the Microsoft Store, then reopen PowerShell.
- **Command not found after install (`blender`, `auto-editor`, `inkscape`):** Restart your terminal so the updated User `PATH` loads, or run `python scripts/doctor.py` to see detected executable paths.
- **Windows UAC canceled on Kdenlive/Audacity:** The installer continues safely; rerun `.\install.ps1 -WithNle` later and click **Yes**.
- **OpenCV `CascadeClassifier` missing (OpenCV 5+):** Already solved — `scripts/face_safe_zones.py` uses OpenCV 5's `cv2.FaceDetectorYN` with the offline YuNet ONNX model.
- **Blender `FFMPEG` format not found (Blender 5.x):** Already solved — `scripts/blender_product_3d.py` renders JPEG frame sequences and encodes MP4 with FFmpeg.
- **Audio peak slightly above `-1 dBTP`:** Run `loudnorm=I=-14.2:TP=-1.2:LRA=6` via FFmpeg or `scripts/local_polish.py`.
