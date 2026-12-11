"""Play one live game on the phone and record what happened.

    python live_run.py <out_dir> [max_seconds]

Needs the screen server running (app.py starts it; or run serve-web by hand).
Taps "Tap to start", lets the bot play until game over, saves annotated
frames (every 0.5 s and every decision) plus a log.
"""
import os
import sys
import time

import cv2

import vision
from bot import SpaceManBot
from phone import Phone

START_BTN = (0.5, 0.875)   # "Tap to start" (normalised)


def main() -> None:
    out = sys.argv[1]
    max_s = float(sys.argv[2]) if len(sys.argv) > 2 else 150
    os.makedirs(out, exist_ok=True)
    logf = open(os.path.join(out, "log.txt"), "w", encoding="utf-8")
    t0 = time.monotonic()

    def log(msg):
        line = f"[{time.monotonic() - t0:6.2f}] {msg}"
        print(line, flush=True)
        logf.write(line + "\n")

    p = Phone(log=log)
    p.start_stream()
    save_next = [False]

    def tap(direction):
        p.tap_button(direction)
        save_next[0] = True

    bot = SpaceManBot(tap=tap, log=log)

    # wait for frames
    while p.frame()[1] is None:
        if time.monotonic() - t0 > 30:
            log("no frames")
            return
        time.sleep(0.1)
    if vision.analyse(p.frame()[1]).game_over:
        log("game over screen -> Continue")
        p.tap_norm(0.5, 0.7025)
        time.sleep(3.0)
    if '--from-score' in sys.argv:
        log("score screen -> Tap to continue -> Practice Game")
        p.tap_norm(0.5, 0.89)
        time.sleep(3.0)
        p.tap_norm(0.5, 0.885)
        time.sleep(6.0)
    if '--start' in sys.argv:
        log("tapping start")
        p.tap_norm(*START_BTN)
    bot.running = True

    last_id, last_save, over_since = -1, 0.0, None
    while time.monotonic() - t0 < max_s:
        fid, img = p.frame()
        if fid == last_id:
            time.sleep(0.003)
            continue
        last_id = fid
        b = bot.on_frame(img)
        now = time.monotonic() - t0
        if save_next[0] or now - last_save >= 0.5:
            cv2.imwrite(os.path.join(out, f"f_{now:07.2f}.jpg"), vision.draw(img, b),
                        [cv2.IMWRITE_JPEG_QUALITY, 70])
            last_save, save_next[0] = now, False
        if b.game_over:
            over_since = over_since or now
            if now - over_since > 1.5:
                log(f"game over seen; rounds={bot.rounds} fps={p.fps:.1f}")
                cv2.imwrite(os.path.join(out, "gameover.jpg"), img)
                break
        else:
            over_since = None
    log(f"done; rounds={bot.rounds}, stream fps={p.fps:.1f}")
    p.stop()
    logf.close()


if __name__ == "__main__":
    main()

