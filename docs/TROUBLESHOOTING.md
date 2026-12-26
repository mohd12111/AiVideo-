# Troubleshooting

- **`winget` not recognized (Windows):** Install **App Installer** from the Microsoft Store, then reopen PowerShell.
- **Command not found after install (`blender`, `auto-editor`, `inkscape`):** Restart your terminal so the updated User `PATH` loads, or run `python ovs.py doctor` to see detected executable paths.
- **Windows UAC canceled on Kdenlive/Audacity:** Tell your AI agent *"Install Kdenlive and Audacity"* later (or run `winget install`) and click **Yes**.
- **OpenCV `CascadeClassifier` missing (OpenCV 5+):** Already solved — `src/graphics/face_safe_zones.py` uses OpenCV 5's `cv2.FaceDetectorYN` with the offline YuNet ONNX model.
- **Blender `FFMPEG` format not found (Blender 5.x):** Already solved — `src/graphics/blender_product_3d.py` renders JPEG frame sequences and encodes MP4 with FFmpeg.
- **Audio peak slightly above `-1 dBTP`:** Run `loudnorm=I=-14.2:TP=-1.2:LRA=6` via FFmpeg or `scripts/local_polish.py`.
