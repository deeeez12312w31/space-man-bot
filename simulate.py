"""Replay a recording through the bot (no phone needed) and print its decisions.

    python simulate.py <video.mp4> [analysis_fps]

The recording can't react to taps, so this checks *what* the bot would do and
*when*: one decision per round, made as soon as the layout settles.
"""
import sys
import time

import cv2

from bot import Settings, SpaceManBot


def main() -> None:
    video = sys.argv[1]
    fps = float(sys.argv[2]) if len(sys.argv) > 2 else 30
    cap = cv2.VideoCapture(video)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 60
    step = max(1, round(src_fps / fps))
    t_video = [0.0]

    def log(msg: str) -> None:
        print(f"[{t_video[0]:6.2f}s] {msg}")

    taps = []
    bot = SpaceManBot(tap=lambda d: taps.append((t_video[0], d)),
                      settings=Settings(tap_gap=0.0, settle_timeout=10.0), log=log)
    bot.running = True
    i = 0
    worst = 0.0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0:
            t_video[0] = i / src_fps
            t0 = time.perf_counter()
            bot.on_frame(frame)
            worst = max(worst, time.perf_counter() - t0)
        i += 1
    print(f"\nrounds seen: {bot.rounds}, taps sent: {len(taps)}, slowest frame analysis: {worst*1000:.1f} ms")


if __name__ == "__main__":
    main()
