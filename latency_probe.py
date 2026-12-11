"""Measure tap -> astronaut-moved delay on the live phone.

From the game-over or start screen: taps Continue / Tap to start, waits for a
settled board, then sends single taps (right, then left, ...) one at a time
and times how long until the astronaut's column changes on the stream.
"""
import sys
import time

import vision
from phone import Phone

CONTINUE = (0.5, 0.70)
START = (0.5, 0.875)


def main() -> None:
    n_taps = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    p = Phone(log=print)
    p.start_stream()
    t0 = time.monotonic()
    while p.frame()[1] is None and time.monotonic() - t0 < 30:
        time.sleep(0.1)

    def board():
        fid, img = p.frame()
        return fid, vision.analyse(img)

    _, b = board()
    if b.game_over:
        print("game over screen -> Continue")
        p.tap_norm(*CONTINUE)
        time.sleep(4)
        p.tap_norm(0.5, 0.89)
        time.sleep(3)
        p.tap_norm(0.5, 0.885)
        time.sleep(6)
    print("Tap to start")
    p.tap_norm(*START)

    # wait for a board with the astronaut standing still for ~0.3 s
    last, since = None, time.monotonic()
    t_wait = time.monotonic()
    while True:
        if time.monotonic() - t_wait > 20:
            print("board never became ready")
            p.stop()
            return
        _, b = board()
        if b.ceiling_up and b.astro_col is not None:
            if b.astro_col == last:
                if time.monotonic() - since > 0.3:
                    break
            else:
                last, since = b.astro_col, time.monotonic()
        time.sleep(0.01)
    print(f"board ready, astronaut in column {last}, stream {p.fps:.1f} fps")

    results = []
    for i in range(n_taps):
        _, b = board()
        cur = b.astro_col
        d = "right" if (cur is not None and cur < 4) else "left"
        t_tap = time.monotonic()
        p.tap_button(d)
        t_sent = time.monotonic()
        moved = None
        while time.monotonic() - t_tap < 4:
            _, b = board()
            if b.astro_col is not None and b.astro_col != cur:
                moved = time.monotonic() - t_tap
                break
            time.sleep(0.005)
        print(f"tap {d}: post took {1000*(t_sent-t_tap):.0f} ms, "
              f"astronaut moved after {('%.0f ms' % (moved*1000)) if moved else 'NO MOVE in 4 s'} ({cur} -> {b.astro_col})")
        results.append(moved)
        time.sleep(0.6)
    ok = [r for r in results if r]
    if ok:
        print(f"average delay {1000*sum(ok)/len(ok):.0f} ms over {len(ok)} taps")
    p.stop()


if __name__ == "__main__":
    main()

