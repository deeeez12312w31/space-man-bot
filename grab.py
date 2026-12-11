"""Grab one frame from the running screen server and save it.

    python grab.py <out.png> [seconds_to_wait]
"""
import sys
import time

import cv2

import vision
from phone import Phone


def main() -> None:
    out = sys.argv[1]
    wait = float(sys.argv[2]) if len(sys.argv) > 2 else 25
    p = Phone()
    p.start_stream()
    t0 = time.monotonic()
    while time.monotonic() - t0 < wait:
        fid, img = p.frame()
        if img is not None and fid > 20:
            cv2.imwrite(out, img)
            b = vision.analyse(img)
            print(f"frame {img.shape}, fps {p.fps:.1f}, up={b.ceiling_up} astro={b.astro_col} over={b.game_over}")
            p.stop()
            return
        time.sleep(0.1)
    print("no frames received")
    p.stop()


if __name__ == "__main__":
    main()
