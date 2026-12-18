# Dost

Dost is a small desk buddy. You touch it and talk, and it reacts with a face, a beep and
a light while the laptop speaks the answer. It also looks at the room: if the room is hot
or dark, it reacts differently.

| Folder | What is in it |
|---|---|
| `firmware/dost/` | Arduino code for the ESP32 |
| `app/` | Main laptop program: USB link, voice, AI, decision rules, database |
| `api/` | FastAPI server (runs inside the main program) and the demo script |
| `web/` | The interface: Dost and his satellites, in React |
| `dashboard/` | The older Streamlit dashboard |
| `tests/` | Automatic tests |
| `data/` | Database, saved weather, error log; `sample.db` is an example |
| `docs/` | `V3_STATUS.md` (what is built and what isn't), `contracts.md` (messages, functions, API, tables) |
| `build/` | Settings for the .exe and the dashboard launcher |

The commands below are for Windows PowerShell, run from the repo folder.

## Wiring

> **PLACEHOLDER: wiring photograph goes here.**
> Save the photo as `docs/wiring.jpg` and replace this block with it.

The pin map is in `firmware/dost/config.h`. This hardware has no servo: Dost accepts the
`"servo"` field in messages and ignores it.

## 1. Python environment

Use **Python 3.11**. With the Python install manager:

```powershell
pymanager install 3.11
& (pymanager list --format=exe 3.11) -m venv .venv
.venv\Scripts\activate
```

## 2. Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

This installs the exact versions, including the small CPU-only torch. On a slow
connection add `--timeout 120 --retries 10 --resume-retries 20`.

The first run of Dost downloads the two AI models (Whisper `base.en` and
`all-MiniLM-L6-v2`) from Hugging Face. After that they are read from your user folder.
No API keys or environment variables are needed.

Two more things, once:

```powershell
python app/get_voice.py                             # Dost's own voice, 60 MB
cd web; npm install; npm run build; cd ..           # the interface, needs Node.js 22 or newer
```

Without the first, Dost uses the Windows voice. Run the second again after changing `web/`.

## 3. Arduino CLI

Only needed to change or upload the firmware. Install it in `%USERPROFILE%\.local\bin`:

```powershell
$bin = "$HOME\.local\bin"
New-Item -ItemType Directory -Force $bin
Invoke-WebRequest https://downloads.arduino.cc/arduino-cli/arduino-cli_1.6.0_Windows_64bit.zip -OutFile "$env:TEMP\arduino-cli.zip"
Expand-Archive "$env:TEMP\arduino-cli.zip" $bin -Force
$env:Path += ";$bin"
arduino-cli version
```

The one-time setup (ESP32 core 3.0.0 and the libraries, 3 to 4 GB) is in
[firmware/README.md](firmware/README.md).

## 4. Firmware: compile and upload

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/dost
arduino-cli board list
arduino-cli upload -p COM5 --fqbn esp32:esp32:esp32 firmware/dost
```

Replace `COM5` with the port from `board list`. The firmware compiles; uploading has
**not been tried yet** on a real board. More help: [firmware/README.md](firmware/README.md).

## 5. Run with the simulator (no hardware)

```powershell
python app/main.py --sim --window
```

This opens Dost in his own window. Without `--window`, open <http://127.0.0.1:8000>.
`--mute` plays no sound.

A fake Dost takes the place of the USB device. Type commands such as
`what is 12 times 7`, and `quit` to stop. The fake Dost's mic always sends silence, so
Dost answers "I didn't hear anything"; choose the laptop's microphone in Settings for real voice.

## 6. Run with the real Dost

Plug Dost in, close any serial monitor, then:

```powershell
python app/main.py --window
```

The port is found automatically (`--port COM5` forces one). Touch the pad and speak for 3
seconds, or type. If the cable is pulled, Dost reconnects by itself.

**Dost's mic noisy or dead?** Choose the laptop's microphone in
Settings. Touching the pad then records from it. What you change in Settings is kept in
`data/settings.json`; the defaults and all other numbers are in `app/config.yaml`.

## 7. API

The API starts **with the main program** (section 5 or 6); there is no separate command,
because only the main program may use the USB port.

- Address: <http://127.0.0.1:8000> (this laptop only)
- Automatic page: <http://127.0.0.1:8000/docs>

## 8. The older dashboard

The interface of section 5 replaces it. It stays until everyone agrees to remove it.

Start the main program first, then in a second window:

```powershell
build\run_dashboard.bat
```

It opens <http://localhost:8501>. A red bar shows when Dost is disconnected or the main
program is not running. To look at the sample data instead:

```powershell
build\run_dashboard.bat -- --db data/sample.db
```

Pages: **Home** (Dost's screen, the room and recent activity, live), **Controls**,
**Analytics**, **Guide** (everything you can ask Dost, with examples) and **Settings**
(connects Spotify). The Spotify player in the sidebar shows on every page.

## Spotify

Dost can play, pause and skip songs on your Spotify account ("play believer",
"play blinding lights by the weeknd", "pause", "next song"). While a song plays, Dost
puts on his headphones. Spotify only allows this for **Premium**
accounts, and the Spotify app must be open on this laptop or your phone.

Connect it once:

1. Open <https://developer.spotify.com/dashboard>, log in and click **Create app**.
2. Add this **Redirect URI** exactly: `http://127.0.0.1:8000/spotify/callback`
3. Tick **Web API**, agree and save.
4. Copy the app's **Client ID** (not the secret) into **Settings**, press
   **Save Client ID**, then **Connect Spotify** and agree.

If Spotify says your account isn't allowed, add your email under the app's
**User Management**. The Client ID and login are kept in `data/spotify.json`, which is
never committed.

## 9. API demo script

With the main program running:

```powershell
python api/client.py
```

It sends 5 typed commands and 2 WAV files and prints the replies. The clips in
`api/samples` are made with a text-to-speech voice. To use your own:
`python api/client.py one.wav two.wav`.

## 10. Tests

```powershell
python -m pytest
```

For the interface (in `web`): `npm test`, and `npm run e2e` with Microsoft Edge.

The tests use the fake Dost; no hardware, microphone or weather service is needed. The
intent tests need the `all-MiniLM-L6-v2` model (downloaded the first time).

## 11. Build the .exe

Build the interface and get the voice first (section 2). Then:

```powershell
pyinstaller build/dost.spec --noconfirm --distpath dist --workpath build/work
dist\dost\dost.exe --sim
```

The whole `dist\dost` folder is the program: `dost.exe`, its libraries, `app\config.yaml`,
the interface in `web\`,
and the AI models in `models\`, so it works offline. Building again
replaces this folder, so copy `dist\dost\data` away first if you want to keep it. Run `dost.exe` without `--sim` for
the real Dost. Its database is in `dist\dost\data`. It opens Dost's window. **Before
giving it to anyone, read "Licence" in `docs/V3_STATUS.md`.** The older dashboard is not inside the .exe:
it needs this repo and the Python environment, and finds the running program's database
by itself.
