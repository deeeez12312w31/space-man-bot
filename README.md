# Space Man bot

Mirrors your iPhone on the PC, watches the game, and taps ◀ / ▶ to move the
astronaut to a safe column before the ceiling slams.

## Run it
Double-click `start.bat`.

## First-time phone setup
1. Install **Apple Devices** (Microsoft Store) or iTunes so Windows has the iPhone USB driver.
2. Plug in the iPhone, unlock it, tap **Trust** on the phone.
3. Turn on **Developer Mode**: Settings → Privacy & Security → Developer Mode (the phone restarts).
   If the option is missing, run once:
   `"%LOCALAPPDATA%\spacebot\venv\Scripts\pymobiledevice3.exe" amfi reveal-developer-mode`
4. The phone must be on **iOS 27 or newer** (the screen-mirroring service the bot uses is new in iOS 27).

## Using it
1. Open Space Man on the phone.
2. **Connect iPhone** (try `userspace` first; it needs no admin rights).
   If it can't connect, pick `tunneld`, and in an **admin** PowerShell run:
   `& "$env:LOCALAPPDATA\spacebot\venv\Scripts\pymobiledevice3.exe" remote tunneld`
   then press Connect again.
3. Press **Tap left / Tap right** and check the astronaut moves on the phone.
4. **Start bot**, then start a game.

## License key
The bot asks for a key the first time it opens. Copy the **Machine ID** it shows,
send it to get a key, paste the key and press **Activate**. Keys are tied to one PC
and can expire (1, 3, 7 or 30 days, or lifetime). **Enter key…** swaps in a new one.

Making keys (owner only, needs the private key, which is not in this repo):
`venv\Scripts\python.exe tools\make_key.py <MACHINE-ID> 3day`

## How it decides
* 9 columns. For each one it measures the gap between the bottom of the
  ceiling block (yellow/black stripe) and the top of the floor pillar.
* The whole ceiling drops the same distance, so more gap = safer.
* It moves to the **nearest** column whose gap is at least the *Safe room*
  setting (415 px by default). If none is that big, it goes to the biggest gap.
  Later levels are faster, so nearer beats roomier.
* It acts the moment a new layout settles; it doesn't wait for the sirens.

## Tuning
* **Gap between taps**: lower = faster moves. If the game drops taps, raise it.
* **Safe room**: if the astronaut gets crushed in columns the bot picked,
  raise it; if it runs too far and is late, lower it.

## Files
* `vision.py`: reads the board from a frame
* `bot.py`: picks the target column and sends taps
* `phone.py`: iPhone screen stream + taps (pymobiledevice3)
* `app.py`: the window
* `simulate.py`, `test_vision.py`, `test_stream.py`: offline tests against a recording
