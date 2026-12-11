"""Run the vision code over the recording and save annotated frames.

    python test_vision.py <video.mp4> <out_dir> [fps]
"""
import os
import sys

import cv2

import vision


def main() -> None:
    video, out_dir = sys.argv[1], sys.argv[2]
    fps = float(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(out_dir, exist_ok=True)
    cap = cv2.VideoCapture(video)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 60
    step = max(1, round(src_fps / fps))
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0:
            b = vision.analyse(frame)
            t = i / src_fps
            room = b.room if b.ceiling_up else "-"
            print(f"t={t:5.2f} up={int(b.ceiling_up)} siren={int(b.siren_lit)} over={int(b.game_over)} "
                  f"astro={b.astro_col} best={b.best_col} room={room}")
            cv2.imwrite(os.path.join(out_dir, f"a_{i:05d}.jpg"), vision.draw(frame, b))
        i += 1


if __name__ == "__main__":
    main()
