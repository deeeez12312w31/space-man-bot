"""Tap one point and report when the screen changes.

    python tap_test.py <nx> <ny> [mode]

mode: tap (default) | slow  (slow = contact, 150 ms hold, release)
"""
import json
import sys
import time

import cv2
import numpy as np

from phone import Phone


def main() -> None:
    nx, ny = float(sys.argv[1]), float(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else "tap"
    p = Phone(log=print)
    p.start_stream()
    t0 = time.monotonic()
    while (p.frame()[1] is None or p.frame()[0] < 15) and time.monotonic() - t0 < 30:
        time.sleep(0.1)
    _, before = p.frame()
    before = cv2.resize(before,(148,320)).astype(np.int16)
    time.sleep(1.0)
    _, still = p.frame()
    noise = np.abs(cv2.resize(still,(148,320)).astype(np.int16) - before).mean()
    print(f"idle change level: {noise:.2f}")

    t_tap = time.monotonic()
    if mode == "slow":
        x, y = round(nx * 65535), round(ny * 65535)
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=3)
        for typ in ("contact", "contact", "release"):
            c.request("POST", "/touch", json.dumps({"type": typ, "x": x, "y": y}))
            c.getresponse().read()
            time.sleep(0.075)
    else:
        p.tap_norm(nx, ny)
    changed = None
    while time.monotonic() - t_tap < 6:
        _, img = p.frame()
        diff = np.abs(cv2.resize(img,(148,320)).astype(np.int16) - before).mean()
        if diff > noise + 8:
            changed = time.monotonic() - t_tap
            break
        time.sleep(0.01)
    print("screen changed after", f"{changed*1000:.0f} ms" if changed else "NOTHING in 6 s")
    p.stop()


if __name__ == "__main__":
    main()

