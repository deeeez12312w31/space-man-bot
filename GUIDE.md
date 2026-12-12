# Space Man bot: full step-by-step guide

The bot mirrors your iPhone's screen to the PC and watches the game. When a
ceiling is about to slam, it taps ◀/▶ to move the astronaut under the column
with the most room. **Use it only in Practice mode.**

---

## Part 1: What you need

- A Windows PC with **Python 3.11+** installed.
- An iPhone with Space Man installed, connected by **USB cable**.
- On the iPhone:
  - **Trust this computer** (accept the prompt when you plug it in).
  - **Developer Mode on**: Settings → Privacy & Security → Developer Mode → On (the phone restarts).
  - No call, FaceTime or app using the camera or mic. That blocks screen mirroring.
- The bot's files (all in the `spacebot` folder):

| File | What it does |
|---|---|
| `app.py` | The window: live phone view, Begin button, Autoplay switch, sliders, log |
| `start.bat` | Double-click to open the app |
| `phone.py` | Connects to the phone, decodes the video stream, sends taps |
| `screen_server.py` | Runs on the PC and talks to the phone (video in, taps out) |
| `vision.py` | Reads each frame: ceiling, floor, astronaut, game over |
| `bot.py` | Decides which column to go to and taps |
| `live_run.py`, `latency_probe.py`, `tap_test.py`, `grab.py`, `simulate.py`, `test_*.py` | Test tools (optional) |

---

## Part 2: One-time install

**Easiest: no Python at all.** Download
[SpaceManBot-windows.zip](https://github.com/qasimixz/space-man-bot/releases/latest/download/SpaceManBot-windows.zip),
unzip it, install the Apple Devices app, and double-click **Start Space Man Bot.bat**
(if Windows says "Windows protected your PC", click More info > Run anyway).
It carries its own Python, so skip the rest of this part.

**Easy way:** install Python 3.13 (tick "Add python.exe to PATH") and the
Apple Devices app, then double-click **`install.bat`**. It does everything
below for you, using the exact library versions in `requirements.txt`.

**By hand:** open **PowerShell** and run these one at a time.

1. Make the Python environment. Keep it in a short path; long paths break pip.

```powershell
python -m venv "$env:LOCALAPPDATA\spacebot\venv"
```

2. Install the libraries. Keep **pymobiledevice3 at exactly 11.65.0**; the code is built for that version.

```powershell
& "$env:LOCALAPPDATA\spacebot\venv\Scripts\python.exe" -m pip install pymobiledevice3==11.65.0 customtkinter opencv-python av numpy pillow
```

3. Check that the phone is seen. It should print your phone with its UDID, a long ID like `00008110-...`.

```powershell
& "$env:LOCALAPPDATA\spacebot\venv\Scripts\pymobiledevice3.exe" usbmux list
```

---

## Part 3: Each time you play

### Step 1: Start the tunnel (needs admin)

The PC reaches the phone's developer services through a tunnel. Open
**PowerShell as Administrator** and run the command below. Leave that window open.

```powershell
& "$env:LOCALAPPDATA\spacebot\venv\Scripts\pymobiledevice3.exe" remote tunneld
```

(The app can launch this itself and will show a Windows admin prompt; accept it.)

### Step 2: Open the app

Double-click **`start.bat`** in the `spacebot` folder.

The app connects on its own. It starts `screen_server.py` if it isn't running,
starts the video, then "warms up" the touch screen. The status turns green
**Connected** and the phone's screen appears on the left.

### Step 3: Play

1. On the phone, open Space Man → **Practice Game**, so the screen says "Tap to start".
2. Press **▶ Begin** in the app. It taps "Tap to start" and turns **Autoplay** on.
3. The bot plays. The bottom line shows the round, the measured tap delay and the fps.
4. Flip **Autoplay** off at any time to take over yourself.
5. When it dies, Autoplay turns off by itself. Go back to the start screen and press Begin again.

Optional: tick **Show what the bot sees** to see the lines it reads. Red is
the ceiling bottom, green the floor top, yellow box the target column and pink box the astronaut.

---

## Part 4: How it works (step by step)

1. **Tunnel.** `pymobiledevice3 remote tunneld` opens a secure tunnel to the
   phone and lists it at `http://127.0.0.1:49151`.
2. **Screen server.** `screen_server.py` uses pymobiledevice3's
   `ScreenStreamServer` (iOS's CoreDevice screen sharing) and serves on `127.0.0.1:8080`:
   - `GET /stream.bin` gives a live H.265 (HEVC) video stream.
   - `POST /touch` with `{"type":"tap","x":..,"y":..}` taps the phone. x and y go
     from 0 to 65535 across the screen.
   - Two Windows fixes are in it. Audio decoding is macOS-only, so audio is
     received but thrown away (without that session the taps don't work). Each
     tap's timing is also logged.
3. **Decoding.** `phone.py` splits the stream into messages: a 4-byte length,
   a type byte (key frame, delta frame, config), then video units. It converts
   them and decodes them with PyAV. **Speed trick:** it only stores the newest
   raw frame and shrinks it to 590×1280 when the bot asks for it. Converting
   every full-size frame made the delay grow to seconds.
4. **Warm-up.** The phone drops the first touches while it authorizes the touch
   surface, so 3 "release" touches are sent right after connecting.
5. **Vision** (`vision.py`, on a 590×1280 frame split into 9 columns):
   - Ceiling bottom = lowest yellow hazard-stripe row in each column (y 318–600).
   - Floor top = climb up from y=1030 while the row is ≥75% grey metal.
   - Room in a column = floor top − ceiling bottom.
   - Astronaut = the column with the most orange belt pixels (plus white suit).
   - Game over = lots of green in the middle panel.
6. **Decision** (`bot.py`):
   - Waits for a settled board: 2 frames in a row that agree, with normal room sizes.
   - Target = the nearest column whose room is close to the best (within 6 px, or ≥ "safe room").
   - Taps ◀ or ▶ the needed number of times, 70 ms apart.
   - Measures how long its taps take to show up on screen, then waits that long
     (plus a margin) before deciding again. That stops it overshooting.
7. **Taps used** (as a fraction of screen width and height):
   - Tap to start (0.5, 0.875)
   - ◀ (0.212, 0.858)
   - ▶ (0.788, 0.858)

---

## Part 5: Fixing problems

| Problem | Fix |
|---|---|
| Phone screen blank in the app | Check the log box. Make sure tunneld (Step 1) is running and the phone is unlocked. Close the app and reopen with `start.bat`. |
| "connect failed" | The phone is locked, not trusted, Developer Mode is off, or the tunnel isn't running. |
| Video works but taps do nothing | Restart the screen server: close the app, end any `python screen_server.py` process in Task Manager, reopen. Make sure tunneld runs **as admin**. |
| First tap ignored | Normal. The warm-up handles it. Press the ◀ test / test ▶ buttons once. |
| Big delay / laggy | Close other heavy programs. The stats line should show ~60 fps and a tap delay of ~100–200 ms. |
| Mirroring refuses to start | Something on the phone is using the camera or mic (call, FaceTime). End it. |
| Window too tall for the screen | In `app.py`, change `self._view_h = 780` to a smaller number, e.g. 600. |
| Bot moves to the wrong column | Lower or raise the "Safe room" slider, or turn on "Show what the bot sees" to check what it reads. |

---

## Part 6: How the project was built, in order

1. **Looked at par.gg's installer** (`par-setup.exe`). It's a packed Python app.
   Unpacking it showed it uses **pymobiledevice3 11.65.0** to mirror the iPhone
   and tap the screen, plus image reading to play Space Man. That told us the
   method: no jailbreak and no phone app, just Apple's own developer screen sharing over USB.
2. **Recorded the game.** A screen recording of Space Man in Practice was used
   to learn the layout: 9 columns, yellow/black hazard stripe at the bottom of
   each ceiling block, grey metal pillars, orange belt on the astronaut, red
   sirens before a slam, and a green game-over panel.
3. **Wrote the vision** (`vision.py`) against frames from the recording, then
   checked it with `test_vision.py` and `simulate.py`, which play the bot on the
   recording.
4. **Set up the Python environment** in `%LOCALAPPDATA%\spacebot\venv`, because
   the session folder's path was too long for pip.
5. **Connected to the phone.** The first try used a userspace tunnel: video worked
   but taps didn't. Fixes, in order:
   - Ran `remote tunneld` **as admin** instead.
   - Wrote `screen_server.py`, because the stock server's audio decoder only
     works on macOS and crashed on Windows. The audio session has to stay open
     for taps to work, so audio is now received and thrown away.
   - Added a warm-up, because the first touches were dropped.
   - `tap_test.py` and `latency_probe.py` were used to prove taps land.
6. **Cut the lag.** At first taps landed 1–4 s late, because every full-size
   frame was converted on the PC and frames piled up. Now only the newest frame
   is kept and shrunk when needed: 60 fps and ~100–200 ms tap delay
   (`lag_check.py` measures it).
7. **Tuned the bot live in Practice** (`live_run.py` saves annotated frames and a
   log for each run). The fixes that came out of this:
   - Wait for 2 matching frames before acting.
   - Measure the tap delay and wait it out, so the bot doesn't overshoot.
   - Find the astronaut by its orange belt, because white clouds fooled the white-suit check.
   - Use the median room size, so one misread column doesn't throw away the board.
   - Loosen the green threshold for game over.

   Result: level 140+.
8. **Built the app** (`app.py` + `start.bat`): live view, Begin, Autoplay switch,
   sliders and log. It connects automatically when opened.

## Part 7: Starting a new chat

Copy the whole `spacebot` folder somewhere permanent, open a new chat in that
folder and paste:

> This folder has my Space Man bot for Practice mode (read GUIDE.md first). It
> mirrors my iPhone over pymobiledevice3 11.65.0 (admin tunneld + screen_server.py
> on port 8080), reads the board with OpenCV (vision.py), and taps ◀/▶ (bot.py).
> The app is app.py / start.bat. I want to: ___
