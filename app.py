"""Space Man bot - window app.

    python app.py

Left: the phone's screen, live. Right: Connect, Begin, Autoplay toggle.
"""
from __future__ import annotations

import os
import queue
import threading
import time
from tkinter import filedialog

import customtkinter as ctk
import cv2
from PIL import Image

import license
import vision
from bot import Settings, SpaceManBot
from phone import Phone

START_BTN = (0.5, 0.875)   # "Tap to start" on the game's start screen (normalised)


class VideoSource:
    """Plays a recording as if it were the phone (for trying the bot without one)."""

    def __init__(self, path: str):
        self.cap = cv2.VideoCapture(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 60
        self.frame_id = 0
        self.latest = None
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        t0 = time.monotonic()
        while not self._stop.is_set():
            ok, f = self.cap.read()
            if not ok:
                break
            self.latest = f
            self.frame_id += 1
            delay = t0 + self.frame_id / self.fps - time.monotonic()
            if delay > 0:
                time.sleep(delay)

    def frame(self):
        return self.frame_id, self.latest

    def tap_button(self, which):
        pass

    def tap_norm(self, x, y):
        pass

    def stop(self):
        self._stop.set()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Space Man bot")
        self.geometry("1000x860")
        self.minsize(900, 700)

        self.logq: queue.Queue[str] = queue.Queue()
        self.settings = Settings()
        self.source = None
        self.bot = SpaceManBot(tap=self._tap, settings=self.settings, log=self.log)
        self._loop_stop = threading.Event()
        self._last_view = None
        self._view_h = 780
        self._overlay = ctk.BooleanVar(value=False)
        self._autoplay = ctk.BooleanVar(value=False)

        # ---- left: live phone screen
        left = ctk.CTkFrame(self)
        left.pack(side="left", fill="both", padx=10, pady=10)
        self.view = ctk.CTkLabel(left, text="Phone screen shows here\nafter Connect",
                                 width=int(self._view_h * vision.REF_W / vision.REF_H), height=self._view_h)
        self.view.pack(padx=8, pady=(8, 4))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(0, 8))
        self.stats = ctk.CTkLabel(row, text="", font=("Consolas", 12))
        self.stats.pack(side="left")
        ctk.CTkCheckBox(row, text="Show what the bot sees", variable=self._overlay).pack(side="right")

        # ---- right: controls
        right = ctk.CTkFrame(self)
        right.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)

        self.status = ctk.CTkLabel(right, text="Not connected", font=("Segoe UI", 15, "bold"), text_color="#e0a030")
        self.status.pack(anchor="w", padx=12, pady=(12, 6))

        lrow = ctk.CTkFrame(right, fg_color="transparent")
        lrow.pack(fill="x", padx=12, pady=(0, 4))
        self.license_lbl = ctk.CTkLabel(lrow, text="", text_color="gray70")
        self.license_lbl.pack(side="left")
        ctk.CTkButton(lrow, text="Enter key…", width=90, fg_color="gray30",
                      command=self.activate_dialog).pack(side="right")

        self.connect_btn = ctk.CTkButton(right, text="Connect iPhone", height=36, command=self.connect)
        self.connect_btn.pack(fill="x", padx=12, pady=4)

        self.begin_btn = ctk.CTkButton(right, text="▶  Begin", height=48, font=("Segoe UI", 16, "bold"),
                                       fg_color="#1f8f4e", hover_color="#187040", command=self.begin)
        self.begin_btn.pack(fill="x", padx=12, pady=(14, 4))
        ctk.CTkLabel(right, text="Taps \"Tap to start\" and turns Autoplay on.\nHave the game's start screen open.",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12)

        self.auto_switch = ctk.CTkSwitch(right, text="Autoplay", font=("Segoe UI", 16, "bold"),
                                         variable=self._autoplay, command=self._autoplay_changed,
                                         switch_width=56, switch_height=28)
        self.auto_switch.pack(anchor="w", padx=12, pady=(18, 4))
        ctk.CTkLabel(right, text="On: the bot plays whatever game is on screen.\nOff: you play.",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12)

        ctk.CTkLabel(right, text="Tuning", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(18, 2))
        self._slider(right, "Gap between taps (ms)", 20, 200, self.settings.tap_gap * 1000,
                     lambda v: setattr(self.settings, "tap_gap", v / 1000))
        self._slider(right, "Safe room (px) - lower = take nearer columns", 360, 460, self.settings.safe_room,
                     lambda v: setattr(self.settings, "safe_room", int(v)))

        row = ctk.CTkFrame(right, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(12, 0))
        ctk.CTkButton(row, text="◀ test", width=80, fg_color="gray30", command=lambda: self._tap("left")).pack(side="left")
        ctk.CTkButton(row, text="test ▶", width=80, fg_color="gray30", command=lambda: self._tap("right")).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Use recording…", fg_color="gray30", command=self.use_recording).pack(side="right")

        ctk.CTkLabel(right, text="Log", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(14, 2))
        self.logbox = ctk.CTkTextbox(right, font=("Consolas", 11))
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        threading.Thread(target=self._frame_loop, daemon=True).start()
        self.after(33, self._ui_tick)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._logfile = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_log.txt"),
                             "w", encoding="utf-8", buffering=1)
        self.log("connecting to the iPhone…")
        self.after(300, self.connect)
        if not self.licensed(quiet=True):
            self.after(500, self.activate_dialog)

    # ------------------------------------------------------------------
    def licensed(self, quiet: bool = False) -> bool:
        """True if a valid key for this PC is saved. Checked again on every Begin/Autoplay."""
        try:
            data = license.check(license.load_saved())
            self.license_lbl.configure(text=license.describe(data), text_color="#3cc46a")
            return True
        except license.LicenseError as e:
            saved = bool(license.load_saved())
            self.license_lbl.configure(text=str(e) if saved else "Not activated", text_color="#e05050")
            if not quiet:
                self.log(f"license: {e if saved else 'enter a key to use the bot'}")
            return False

    def activate_dialog(self):
        win = ctk.CTkToplevel(self)
        win.title("Activate Space Man bot")
        win.geometry("560x260")
        win.transient(self)
        win.after(100, win.grab_set)
        mid = license.machine_id()
        ctk.CTkLabel(win, text="Send this Machine ID to get a key:", anchor="w").pack(fill="x", padx=16, pady=(16, 2))
        r = ctk.CTkFrame(win, fg_color="transparent")
        r.pack(fill="x", padx=16)
        e_mid = ctk.CTkEntry(r, font=("Consolas", 15))
        e_mid.insert(0, mid)
        e_mid.configure(state="readonly")
        e_mid.pack(side="left", fill="x", expand=True)

        def copy():
            self.clipboard_clear()
            self.clipboard_append(mid)
        ctk.CTkButton(r, text="Copy", width=70, command=copy).pack(side="left", padx=(6, 0))
        ctk.CTkLabel(win, text="Paste your key:", anchor="w").pack(fill="x", padx=16, pady=(14, 2))
        e_key = ctk.CTkEntry(win, font=("Consolas", 11))
        e_key.pack(fill="x", padx=16)
        msg = ctk.CTkLabel(win, text="", text_color="#e05050")
        msg.pack(fill="x", padx=16, pady=4)

        def activate():
            key = e_key.get().strip()
            try:
                data = license.check(key, mid)
            except license.LicenseError as err:
                msg.configure(text=str(err))
                return
            license.save(key)
            self.licensed()
            self.log(f"activated - {license.describe(data)}")
            win.destroy()
        ctk.CTkButton(win, text="Activate", command=activate).pack(pady=(4, 12))

    # ------------------------------------------------------------------
    def _slider(self, parent, label, lo, hi, val, setter):
        lab = ctk.CTkLabel(parent, text=f"{label}: {int(val)}")
        lab.pack(anchor="w", padx=12)

        def changed(v):
            lab.configure(text=f"{label}: {int(v)}")
            setter(v)
        s = ctk.CTkSlider(parent, from_=lo, to=hi, command=changed)
        s.set(val)
        s.pack(fill="x", padx=12)

    def log(self, msg: str):
        self.logq.put(time.strftime("%H:%M:%S ") + msg)

    def _tap(self, which: str):
        if self.source is not None:
            threading.Thread(target=self.source.tap_button, args=(which,), daemon=True).start()

    # ------------------------------------------------------------------
    def connect(self):
        if isinstance(self.source, Phone) and self.source.frame()[1] is not None:
            self.log("already connected")
            return
        self._close_source()
        phone = Phone(log=self.log)
        self.source = phone
        self.status.configure(text="Connecting…", text_color="#e0a030")
        self.connect_btn.configure(state="disabled")

        def go():
            try:
                phone.connect()
                self.after(0, lambda: self.status.configure(text="Connected", text_color="#3cc46a"))
            except Exception as e:
                self.log(f"connect failed: {e}")
                self.after(0, lambda: self.status.configure(text="Connect failed - see log", text_color="#e05050"))
            finally:
                self.after(0, lambda: self.connect_btn.configure(state="normal"))
        threading.Thread(target=go, daemon=True).start()

    def begin(self):
        if self.source is None:
            self.log("connect first")
            return
        if not self.licensed():
            self.activate_dialog()
            return
        self.bot = SpaceManBot(tap=self._tap_sync, settings=self.settings, log=self.log)  # fresh round count
        self.log("Begin: tapping \"Tap to start\"")
        threading.Thread(target=self.source.tap_norm, args=START_BTN, daemon=True).start()
        self._autoplay.set(True)
        self._autoplay_changed()

    def _tap_sync(self, which: str):
        if self.source is not None:
            self.source.tap_button(which)

    def _autoplay_changed(self):
        on = self._autoplay.get()
        if on and not self.licensed():
            self._autoplay.set(False)
            on = False
            self.activate_dialog()
        self.bot.tap = self._tap_sync
        self.bot.running = on
        self.log("Autoplay ON" if on else "Autoplay OFF")

    def use_recording(self):
        path = filedialog.askopenfilename(title="Pick a Space Man recording",
                                          filetypes=[("Video", "*.mp4 *.mov *.mkv"), ("All", "*.*")])
        if not path:
            return
        self._close_source()
        self.source = VideoSource(path)
        self.status.configure(text="Playing a recording (taps go nowhere)", text_color="#8888ff")
        self.log(f"playing recording {path}")

    def _close_source(self):
        if self.source is not None:
            self.source.stop()
        self.source = None

    # ------------------------------------------------------------------
    def _frame_loop(self):
        """Runs the bot on every new frame, as fast as frames arrive."""
        last_id = -1
        while not self._loop_stop.is_set():
            src = self.source
            if src is None:
                time.sleep(0.05)
                continue
            fid, img = src.frame()
            if img is None or fid == last_id:
                time.sleep(0.003)
                continue
            last_id = fid
            b = self.bot.on_frame(img)
            self._last_view = (img, b)
            if b.game_over and self._autoplay.get():
                self.after(0, self._game_over)

    def _game_over(self):
        if self._autoplay.get():
            self._autoplay.set(False)
            self.bot.running = False
            self.log(f"game over after {self.bot.rounds} rounds - Autoplay off. "
                     f"Get back to the start screen and press Begin.")

    def _ui_tick(self):
        while not self.logq.empty():
            line = self.logq.get()
            self.logbox.insert("end", line + "\n")
            self.logbox.see("end")
            try:
                self._logfile.write(line + "\n")
            except Exception:
                pass
        if self._last_view is not None and not getattr(self, "_logged_view", False):
            self._logged_view = True
            self.log("phone screen is showing")
        lv = self._last_view
        if lv is not None:
            img, b = lv
            shown = vision.draw(img, b) if self._overlay.get() else vision.normalize(img)
            h = self._view_h
            w = int(h * vision.REF_W / vision.REF_H)
            rgb = cv2.cvtColor(cv2.resize(shown, (w, h)), cv2.COLOR_BGR2RGB)
            self.view.configure(image=ctk.CTkImage(Image.fromarray(rgb), size=(w, h)), text="")
            fps = getattr(self.source, "fps", 0) or 0
            lat = f"{self.bot.latency*1000:.0f} ms" if self.bot.latency else "-"
            self.stats.configure(text=f"round {self.bot.rounds}  |  tap delay {lat}  |  {fps:4.1f} fps")
        self.after(33, self._ui_tick)

    def on_close(self):
        self._loop_stop.set()
        self.bot.running = False
        self._close_source()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
