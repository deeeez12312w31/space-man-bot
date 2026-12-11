"""Decision loop: look at each frame, move the astronaut to the column with
the most room before the ceiling slams.

The game speeds up every level, so the bot never waits for the sirens: it
starts moving the moment a new, settled layout appears, sends taps in a fast
burst, then checks where the astronaut actually ended up and corrects.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

import vision


@dataclass
class Settings:
    tap_gap: float = 0.07         # seconds between taps in a burst
    settle_timeout: float = 1.4  # max wait for the astronaut to arrive before re-checking
    stable_frames: int = 2        # identical ceiling readings needed before acting
    stable_px: int = 4            # how close two readings must be to count as identical
    min_rest_room: int = 330      # below this the ceiling is still moving
    safe_room: int = 415          # columns with at least this much room survived in the recording


class SpaceManBot:
    def __init__(self, tap: Callable[[str], None], settings: Optional[Settings] = None,
                 log: Callable[[str], None] = print):
        self.tap = tap                      # tap("left") / tap("right")
        self.s = settings or Settings()
        self.log = log
        self.running = False
        self.last_board: Optional[vision.Board] = None
        self._prev_ceil = None
        self._stable = 0
        self._layout = None                 # ceiling readings of the current round
        self._ceil_memory = [None] * vision.COLS
        self._busy_until = 0.0
        self._expected_col: Optional[int] = None
        self.target: Optional[int] = None
        self.latency: Optional[float] = None  # measured tap -> seen-moving delay (s)
        self._burst_t: Optional[float] = None
        self._burst_from: Optional[int] = None
        self.rounds = 0
        self.level_times: list[float] = []
        self._round_start = None

    # ------------------------------------------------------------------
    def _same(self, a, b) -> bool:
        if a is None or b is None:
            return False
        return all(x is not None and y is not None and abs(x - y) <= self.s.stable_px
                   for x, y in zip(a, b))

    def _settled_board(self, b: vision.Board) -> Optional[vision.Board]:
        """Return the board only once the ceiling has stopped moving."""
        if not b.ceiling_up:
            self._prev_ceil = None
            self._stable = 0
            return None
        # Fill a stripe hidden for one frame (siren glow) from memory.
        ceil = list(b.ceil_bottom)
        for c, v in enumerate(ceil):
            if v is None and self._ceil_memory[c] is not None:
                ceil[c] = self._ceil_memory[c]
        if self._same(ceil, self._prev_ceil):
            self._stable += 1
        else:
            self._stable = 0
        self._prev_ceil = ceil
        if self._stable + 1 < self.s.stable_frames:
            return None
        if any(v is None for v in ceil):
            return None
        # Resting ceiling: every column has at least ~350 px of room. Anything
        # less means the ceiling is still moving (slamming or rising back).
        room = [b.floor_top[c] - ceil[c] for c in range(vision.COLS)]
        if sorted(room)[len(room) // 2] < self.s.min_rest_room:
            return None
        self._ceil_memory = ceil
        b.ceil_bottom = ceil
        b.room = room
        return b

    def choose_target(self, room: list, cur: int) -> int:
        """Nearest column that is safe; if none reach the safe line, the roomiest.

        Later levels give less time, so a safe column 1 step away beats a
        slightly roomier one 6 steps away.
        """
        best = max(room)
        line = min(best - 6, self.s.safe_room)
        ok = [c for c, r in enumerate(room) if r >= line]
        return min(ok, key=lambda c: (abs(c - cur), -room[c]))

    # ------------------------------------------------------------------
    def on_frame(self, frame) -> vision.Board:
        b = vision.analyse(frame)
        self.last_board = b
        if not self.running or b.game_over:
            return b

        sb = self._settled_board(b)
        if sb is None:
            return b

        now = time.monotonic()
        if not self._same(sb.ceil_bottom, self._layout):
            self._layout = list(sb.ceil_bottom)
            self.rounds += 1
            if self._round_start is not None:
                self.level_times.append(now - self._round_start)
            self._round_start = now
            self._busy_until = 0.0
            self.log(f"round {self.rounds}: room={sb.room} best={sb.best_col} astro={sb.astro_col}")

        cur = sb.astro_col
        if cur is None:
            return b
        target = self.choose_target(sb.room, cur)
        self.target = target

        # Measure the real tap -> seen-moving delay from our own taps.
        if self._burst_t is not None and cur != self._burst_from:
            sample = now - self._burst_t
            self.latency = sample if self.latency is None else 0.6 * self.latency + 0.4 * sample
            self.log(f"  tap delay {sample*1000:.0f} ms (avg {self.latency*1000:.0f} ms)")
            self._burst_t = None

        if now < self._busy_until:
            # Still waiting for the last burst to land.
            if cur == self._expected_col:
                self._busy_until = 0.0
            else:
                return b

        diff = target - cur
        if diff == 0:
            return b
        direction = "right" if diff > 0 else "left"
        n = abs(diff)
        self.log(f"  move {direction} x{n} ({cur} -> {target})")
        self._burst_t = time.monotonic()
        self._burst_from = cur
        for i in range(n):
            self.tap(direction)
            if i < n - 1:
                time.sleep(self.s.tap_gap)
        self._expected_col = target
        # Don't re-check until the taps have had time to show up on screen
        # (measured delay + the burst itself + a margin).
        wait = (self.latency or self.s.settle_timeout) + (n - 1) * self.s.tap_gap + 0.35
        self._busy_until = time.monotonic() + wait
        return b



