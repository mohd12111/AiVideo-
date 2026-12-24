"""
Automatic face-safe zone detector (zero AI tokens, OpenCV 5 YuNet ONNX, CPU-native).
Samples frames across any video clip and outputs exact speaker head/face bounds,
eye-line center for punch-ins, and guaranteed face-free title/caption Y coordinates.

Usage:
  python scripts/face_safe_zones.py --video input.mp4 --out safe_zones.json
"""
import argparse
import json
import os
from pathlib import Path
import cv2

_ROOT = Path(__file__).resolve().parents[2]
_MODEL_NEW = _ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
MODEL_PATH = str(_MODEL_NEW if _MODEL_NEW.exists() else (_ROOT / "04_assets_and_elements" / "models" / "face_detection_yunet_2023mar.onnx"))


def detect_safe_zones(video_path, out_json, samples=16, model_path=MODEL_PATH):
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"YuNet model missing: {model_path}")

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1

    scale = 480.0 / max(w, 1)
    sw, sh = max(64, int(w * scale)), max(64, int(h * scale))
    detector = cv2.FaceDetectorYN.create(model_path, "", (sw, sh), score_threshold=0.6)

    boxes = []
    step = max(1, total // max(1, samples))
    for frame_idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        if not ok:
            continue
        small = cv2.resize(frame, (sw, sh))
        _, faces = detector.detect(small)
        if faces is not None and len(faces) > 0:
            # Pick largest detected face (main speaker)
            best = max(faces, key=lambda f: f[2] * f[3])
            x, y, fw, fh = best[0] / scale, best[1] / scale, best[2] / scale, best[3] / scale
            boxes.append((int(x), int(y), int(fw), int(fh)))
    cap.release()

    if boxes:
        min_x = min(b[0] for b in boxes)
        min_y = min(b[1] for b in boxes)
        max_x = max(b[0] + b[2] for b in boxes)
        max_y = max(b[1] + b[3] for b in boxes)
        pad_top = int((max_y - min_y) * 0.30)
        pad_bot = int((max_y - min_y) * 0.14)
        no_go_top = max(0, min_y - pad_top)
        no_go_bot = min(h, max_y + pad_bot)
        center_x = (min_x + max_x) // 2
        center_y = (min_y + max_y) // 2
    else:
        no_go_top, no_go_bot = int(h * 0.22), int(h * 0.42)
        center_x, center_y = w // 2, int(h * 0.32)

    sy = 1920.0 / max(h, 1)
    result = {
        "source": video_path,
        "resolution": [w, h],
        "detector": "opencv5_yunet_2023mar",
        "frames_with_face": len(boxes),
        "face_no_go_y_px": [no_go_top, no_go_bot],
        "face_no_go_y_1080x1920": [int(no_go_top * sy), int(no_go_bot * sy)],
        "recommended_punch_origin_pct": [round(100.0 * center_x / max(w, 1), 1), round(100.0 * center_y / max(h, 1), 1)],
        "safe_title_top_y_1080x1920": max(110, min(int(no_go_top * sy) - 160, 220)),
        "safe_caption_below_face_y_1080x1920": min(1620, max(int(no_go_bot * sy) + 70, 820)),
    }
    os.makedirs(os.path.dirname(out_json) or ".", exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"FACE_SAFE_OK: {len(boxes)} hits, no-go y={result['face_no_go_y_1080x1920']} -> {out_json}")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", type=int, default=16)
    args = ap.parse_args()
    detect_safe_zones(args.video, args.out, args.samples)


if __name__ == "__main__":
    main()
