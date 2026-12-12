"""iPhone link: mirror the screen and send taps.

Uses pymobiledevice3's built-in screen server (iOS 27+, no jailbreak):

    pymobiledevice3 developer core-device display serve-web

That server streams the screen as HEVC on /stream.bin and accepts taps on
POST /touch. This module starts it, decodes the stream with PyAV, keeps the
newest frame, and sends taps.
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import subprocess
import sys
import threading
import time
from typing import Callable, Optional

import av
import numpy as np

import vision

HOST = "127.0.0.1"
PORT = 8080


# ----------------------------------------------------------------------
# Stream decoding
# ----------------------------------------------------------------------
def hvcc_to_annexb(hvcc: bytes) -> bytes:
    """Pull VPS/SPS/PPS out of an hvcC record as Annex-B (start-code) NALs."""
    out = bytearray()
    pos = 22
    num_arrays = hvcc[pos]
    pos += 1
    for _ in range(num_arrays):
        pos += 1  # array_completeness + NAL type
        count = int.from_bytes(hvcc[pos:pos + 2], "big")
        pos += 2
        for _ in range(count):
            n = int.from_bytes(hvcc[pos:pos + 2], "big")
            pos += 2
            out += b"\x00\x00\x00\x01" + hvcc[pos:pos + n]
            pos += n
    return bytes(out)


def lp_to_annexb(data: bytes) -> bytes:
    """4-byte length-prefixed NALs -> Annex-B."""
    out = bytearray()
    pos = 0
    while pos + 4 <= len(data):
        n = int.from_bytes(data[pos:pos + 4], "big")
        pos += 4
        out += b"\x00\x00\x00\x01" + data[pos:pos + n]
        pos += n
    return bytes(out)


class StreamDecoder:
    """Feed it /stream.bin messages; it calls on_frame(bgr ndarray)."""

    def __init__(self, on_frame: Callable[[np.ndarray], None]):
        self.on_frame = on_frame
        self.params = b""
        self.ctx = None
        self.got_key = False
        self.buf = bytearray()

    def set_config(self, description_b64: str) -> None:
        self.params = hvcc_to_annexb(base64.b64decode(description_b64))
        self._reset()

    def _reset(self) -> None:
        self.ctx = av.CodecContext.create("hevc", "r")
        self.ctx.thread_type = "NONE"   # lowest latency
        self.got_key = False

    def feed(self, chunk: bytes) -> None:
        self.buf += chunk
        while len(self.buf) >= 5:
            n = int.from_bytes(self.buf[:4], "big")
            if len(self.buf) < 4 + n:
                return
            mtype = self.buf[4]
            data = bytes(self.buf[5:4 + n])
            del self.buf[:4 + n]
            self._message(mtype, data)

    def _message(self, mtype: int, data: bytes) -> None:
        if mtype == 3:  # new decoder config (display switched)
            info = json.loads(data)
            self.set_config(info["description"])
            return
        if mtype in (4, 5):  # rotation / online state
            return
        if mtype == 2 or self.ctx is None:
            self._reset()
        key = mtype in (0, 2)
        if key:
            self.got_key = True
        if not self.got_key:
            return
        payload = (self.params if key else b"") + lp_to_annexb(data)
        try:
            frames = self.ctx.decode(av.Packet(payload))
        except av.error.FFmpegError:
            self.got_key = False   # wait for the next keyframe
            return
        # Hand over the raw decoded frame; converting it to pixels is done
        # later, only for the frame the bot actually looks at. Decoding must
        # keep up with the stream or a backlog (= delay) builds up.
        for f in frames:
            self.on_frame(f)


def crop_padding(img: np.ndarray) -> np.ndarray:
    """Under fast motion the phone can shrink the picture into the top-left
    corner with flat padding; cut that padding off."""
    h, w = img.shape[:2]
    gray = img.mean(axis=2)
    col_std = gray.std(axis=0)
    row_std = gray.std(axis=1)
    x1 = w
    while x1 > w // 3 and col_std[x1 - 1] < 1.5:
        x1 -= 1
    y1 = h
    while y1 > h // 3 and row_std[y1 - 1] < 1.5:
        y1 -= 1
    if x1 < w - 4 or y1 < h - 4:
        return img[:y1, :x1]
    return img


# ----------------------------------------------------------------------
# Phone connection
# ----------------------------------------------------------------------
class Phone:
    def __init__(self, log: Callable[[str], None] = print, port: int = PORT):
        self.log = log
        self.port = port
        self.server: Optional[subprocess.Popen] = None
        self.latest: Optional[np.ndarray] = None
        self._raw = None
        self._conv_id = -1
        self.frame_time = 0.0
        self.frame_id = 0
        self.fps = 0.0
        self._stop = threading.Event()
        self._reader: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._touch_conn: Optional[http.client.HTTPConnection] = None

    # -- server --------------------------------------------------------
    @staticmethod
    def tunnel_udids() -> list:
        """UDIDs that the admin tunnel (tunneld) currently has a tunnel for."""
        try:
            conn = http.client.HTTPConnection("127.0.0.1", 49151, timeout=2)
            conn.request("GET", "/")
            data = json.loads(conn.getresponse().read())
            conn.close()
            return list(data.keys())
        except (OSError, ValueError, http.client.HTTPException):
            return []

    def ensure_tunnel(self, timeout: float = 40) -> str:
        """Start the admin tunnel if it isn't running (Windows asks for admin
        once) and return the phone's UDID."""
        udids = self.tunnel_udids()
        if not udids:
            # python.exe -m pymobiledevice3: python.exe is signed (Smart App Control blocks the
            # unsigned pymobiledevice3.exe) and the no-install download has no pymobiledevice3.exe.
            exe = sys.executable
            if exe.lower().endswith("pythonw.exe"):
                exe = exe[:-len("pythonw.exe")] + "python.exe"
            self.log("starting the admin tunnel - approve the Windows admin prompt")
            import ctypes
            ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, "-m pymobiledevice3 remote tunneld", None, 7)
            t0 = time.monotonic()
            while not udids and time.monotonic() - t0 < timeout:
                time.sleep(1)
                udids = self.tunnel_udids()
        if not udids:
            raise RuntimeError("no iPhone tunnel - is the phone plugged in, unlocked and trusted?")
        self.log(f"tunnel ready for {udids[0]}")
        return udids[0]

    def start_server(self, udid: str = "") -> None:
        """Video-only screen server over the admin tunnel (see screen_server.py)."""
        here = os.path.dirname(os.path.abspath(__file__))
        # Run the server with python.exe, not pythonw.exe: under pythonw the
        # phone never sent video. CREATE_NO_WINDOW keeps it hidden anyway.
        py = sys.executable
        console_py = os.path.join(os.path.dirname(py), "python.exe")
        if os.path.basename(py).lower() == "pythonw.exe" and os.path.exists(console_py):
            py = console_py
        cmd = [py, "-u", os.path.join(here, "screen_server.py"), "--port", str(self.port)]
        if udid:
            cmd += ["--udid", udid]
        self._udid = udid
        self._last_start = time.monotonic()
        self.log("starting screen server")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.server = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, errors="replace", creationflags=flags)
        threading.Thread(target=self._pipe_server_log, daemon=True).start()

    def _pipe_server_log(self) -> None:
        assert self.server and self.server.stdout
        for line in self.server.stdout:
            line = line.rstrip()
            if line:
                if "camera or microphone is in use" in line:
                    self.media_busy = True
                    self.log("PHONE SAYS: its camera or microphone is in use (call, FaceTime, Camera, "
                             "Voice Memos, Snapchat...). Close that on the phone - the bot retries by itself.")
                    continue
                if line.startswith(("Traceback", "  File", "    ")) or "asyncio" in line:
                    continue
                self.log("[phone] " + line)
        self.log(f"[phone] screen server exited (code {self.server.poll()})")

    def server_alive(self) -> bool:
        return self.server is not None and self.server.poll() is None

    def server_reachable(self) -> bool:
        """Is a screen server already answering on our port?"""
        try:
            conn = http.client.HTTPConnection(HOST, self.port, timeout=2)
            conn.request("GET", "/codec")
            conn.getresponse().read()
            conn.close()
            return True
        except (OSError, http.client.HTTPException):
            return False

    def connect(self) -> None:
        """Everything needed to see and tap the phone: admin tunnel, screen
        server (reusing one that's already running), stream, tap warm-up."""
        if self.server_reachable():
            self.log("screen server already running - using it")
        else:
            try:
                udid = self.ensure_tunnel()
                self.start_server(udid)
            except Exception as e:  # the stream loop keeps retrying
                self.log(f"phone not ready yet ({e}) - will keep trying")
                self._last_start = time.monotonic()
        self.start_stream()
        t0 = time.monotonic()
        hinted = False
        while self._raw is None and not self._stop.is_set():
            if not hinted and time.monotonic() - t0 > 20:
                hinted = True
                self.log("still no picture - unlock the phone and close anything using its camera/mic")
            time.sleep(0.1)
        if self._raw is None:
            raise RuntimeError("stopped before the phone sent a picture")
        self.warm_up()
        self.log("connected - ready")

    # -- stream --------------------------------------------------------
    def _get(self, path: str, timeout: float = 5.0):
        conn = http.client.HTTPConnection(HOST, self.port, timeout=timeout)
        conn.request("GET", path)
        return conn, conn.getresponse()

    def start_stream(self) -> None:
        self._stop.clear()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _store(self, frame) -> None:
        with self._lock:
            self._raw = frame
            self.frame_id += 1
            self.frame_time = time.monotonic()

    def _read_loop(self) -> None:
        count, t0 = 0, time.monotonic()
        while not self._stop.is_set():
            try:
                conn, r = self._get("/codec")
                if r.status != 200:
                    r.read()
                    conn.close()
                    self._restart_server_if_dead(RuntimeError(f"codec {r.status}"))
                    time.sleep(1)
                    continue
                codec = json.loads(r.read())
                conn.close()

                def got(img):
                    nonlocal count, t0
                    self._store(img)
                    count += 1
                    now = time.monotonic()
                    if now - t0 >= 1.0:
                        self.fps = count / (now - t0)
                        count, t0 = 0, now

                dec = StreamDecoder(got)
                dec.set_config(codec["description"])
                conn, r = self._get("/stream.bin", timeout=10)
                if r.status != 200:
                    self.log(f"stream not ready ({r.status}), retrying")
                    r.read()
                    conn.close()
                    time.sleep(1)
                    continue
                self.log("screen stream connected")
                while not self._stop.is_set():
                    chunk = r.read1(65536)
                    if not chunk:
                        break
                    dec.feed(chunk)
                conn.close()
                if not self._stop.is_set():
                    self.log("screen stream ended, reconnecting")
            except (OSError, http.client.HTTPException, ValueError, KeyError) as e:
                if not self._stop.is_set():
                    self._restart_server_if_dead(e)
                    time.sleep(1.5)

    def _restart_server_if_dead(self, err) -> None:
        """The screen server can quit (e.g. the phone's mic/camera was busy).
        Start it again every few seconds until the phone lets us mirror."""
        last = max(getattr(self, "frame_time", 0) or 0, getattr(self, "_last_start", 0))
        if self.server_alive() and time.monotonic() - last > 45:
            self.log("phone sent no picture for 45 s - restarting the screen server "
                     "(make sure the phone is unlocked with the screen on)")
            self.server.kill()
            self.server.wait(5)
        if self.server_alive() or self.server_reachable():
            now = time.monotonic()
            if now - getattr(self, "_last_wait_log", 0) > 10:
                self._last_wait_log = now
                self.log(f"waiting for the phone's picture ({err})")
            return
        if time.monotonic() - getattr(self, "_last_start", 0) < 4:
            return
        udids = self.tunnel_udids()
        if not udids:
            if not getattr(self, "_asked_tunnel", False):
                self._asked_tunnel = True   # ask for admin once, not every few seconds
                try:
                    udids = [self.ensure_tunnel()]
                except Exception as e:
                    self.log(f"phone not reachable yet: {e}")
            if not udids:
                self.log("waiting for the iPhone - plug it in, unlock it, tap Trust")
                self._last_start = time.monotonic()
                return
        udid = udids[0]
        self.media_busy = False
        self.log("screen server stopped - starting it again")
        self.start_server(udid)

    def frame(self):
        """Newest frame as a small BGR image (vision's 590x1280), converted
        only once per new frame."""
        with self._lock:
            fid, raw = self.frame_id, self._raw
        if raw is None:
            return fid, None
        if fid != self._conv_id:
            img = raw.reformat(width=vision.REF_W, height=vision.REF_H, format="bgr24").to_ndarray()
            img = crop_padding(img)
            self.latest = img
            self._conv_id = fid
        return fid, self.latest

    # -- input ---------------------------------------------------------
    def _post(self, body: str) -> bool:
        for attempt in range(2):
            try:
                if self._touch_conn is None:
                    self._touch_conn = http.client.HTTPConnection(HOST, self.port, timeout=2)
                    self._touch_conn.connect()
                    # no Nagle: send each tap immediately
                    import socket
                    self._touch_conn.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self._touch_conn.request("POST", "/touch", body, {"Content-Type": "application/json"})
                self._touch_conn.getresponse().read()
                return True
            except (OSError, http.client.HTTPException):
                self._touch_conn = None
        return False

    def warm_up(self) -> None:
        """The phone drops the first touches while it authorises the touch
        surface. Send finger-lift reports (they press nothing) until that's
        done, so the first real tap lands."""
        for _ in range(3):
            self._post(json.dumps({"type": "release", "x": 32768, "y": 1000}))
            time.sleep(0.4)
        self.warmed = True

    def tap_norm(self, nx: float, ny: float) -> None:
        if not getattr(self, "warmed", False):
            self.warm_up()
        body = json.dumps({"type": "tap",
                           "x": max(0, min(65535, round(nx * 65535))),
                           "y": max(0, min(65535, round(ny * 65535)))})
        if not self._post(body):
            self.log("tap failed")
        return
        for attempt in range(2):
            try:
                if self._touch_conn is None:
                    self._touch_conn = http.client.HTTPConnection(HOST, self.port, timeout=2)
                self._touch_conn.request("POST", "/touch", body, {"Content-Type": "application/json"})
                self._touch_conn.getresponse().read()
                return
            except (OSError, http.client.HTTPException):
                self._touch_conn = None
        self.log("tap failed")

    def tap_button(self, which: str) -> None:
        x, y = vision.LEFT_BTN if which == "left" else vision.RIGHT_BTN
        self.tap_norm(x / vision.REF_W, y / vision.REF_H)

    # -- shutdown ------------------------------------------------------
    def stop(self) -> None:
        self._stop.set()
        if self.server_alive():
            self.server.terminate()
            try:
                self.server.wait(5)
            except subprocess.TimeoutExpired:
                self.server.kill()
        self.server = None
