# Handoff

> **V3 (December 2026):** this file describes version 2. For the present state read
> [V3_STATUS.md](V3_STATUS.md).

**Part 2 is finished in software; section 7 has its status, commands, decisions and what
is left to do by hand.** Sections 1 to 6 are the Part 1 notes. Where they say "Part 2
must build" or "placeholder", that work is now done.

Part 1 built the repo, the contracts, the firmware and the laptop core (Hadi's files
from the plan, section 2). Part 2 builds voice, weather, speaking, the API, the
dashboard and the .exe. The plan (`Dost 10-Day Implementation Plan`) is still the
source of truth; `docs/contracts.md` is the agreed interface.

**One change from the plan:** the servo and the 470 µF capacitor are not in the
hardware. The firmware has no servo code. The message format is unchanged: the laptop
still sends `"servo"` (for example `"nod"`) and Dost accepts and ignores it.

---

## 1. What's finished

### Repo

| Path | State |
|---|---|
| `firmware/dost/` | Done. Compiles for `esp32:esp32:esp32` (see section 6) |
| `firmware/README.md` | Compile, upload and monitor commands |
| `app/` | Laptop core done; `stt.py`, `weather.py`, `speak.py` are placeholders |
| `api/`, `dashboard/`, `build/` | Empty (`.gitkeep`), for Part 2 |
| `tests/` | pytest for math, number words, intent, every decision rule, messages and link |
| `data/sample.db` | Sample database for the dashboard (made by the simulator) |
| `docs/contracts.md` | The three meeting points |
| `requirements.txt` | Exact versions installed in the Python 3.11 venv |

### Firmware (`firmware/dost/`)

| File | What it does |
|---|---|
| `config.h` | All pins (plan section 5) and timings |
| `sensors.h/.cpp` | DHT22 every 2 s, LDR (GPIO34) every 1 s as an average of 8, one reading a second. A failed DHT read sends `"temp":null,"hum":null,"ok":false` |
| `faces.h/.cpp` | 8 faces from simple shapes (U8g2), blink every 3–6 s (not when sleepy/offline), one text line (21 chars, UTF-8, so `°` works), "DOST" boot screen for 1 s |
| `actuators.h/.cpp` | Buzzer patterns without waiting: short (80 ms), double, alert (3 beeps). RGB LED with PWM. No servo |
| `audio.h/.cpp` | INMP441 over I2S (core 3.x `ESP_I2S`), 16 kHz, sends 16-bit PCM in 256-sample pieces while recording. If the mic gives nothing it sends silence, so the laptop always gets exactly `bytes` bytes |
| `messages.h/.cpp` | Line-delimited JSON at 921600 baud. React, Listen, Ping; unknown command or face → neutral; lines over 256 chars or not JSON are dropped; ack after the face is drawn; offline face + dim blue after 10 s of silence |
| `dost.ino` | Setup and loop; touch pad on GPIO4 with 3 s debounce |

### Laptop core (`app/`)

| File | What it does |
|---|---|
| `link.py` | `DostLink`: reader thread + writer thread, finds Dost by USB chip (CP210x, CH340, FTDI, Espressif), reconnects every 1 s, ping every 2 s, skips out-of-range readings (keeps last good), reads sound clips, ids and `wait_ack()`. Pure helpers `parse_line`, `clean_reading`, `encode` |
| `simulator.py` | `FakeSerial`: a fake Dost behind the same serial interface (readings, acks, listen → silent clip, offline after 10 s, unknown face → neutral, `set_room()`, `touch()`, `unplug()`/`replug()`). Run directly to rebuild `data/sample.db` |
| `db.py` | `Database`: the two tables from 9.3, WAL mode, thread-safe inserts, `recent_interactions()`, `recent_readings()` |
| `intents.yaml` | 16–18 examples per command type, plus 10 "unknown" |
| `intent.py` | all-MiniLM-L6-v2, closest example = command, similarity = confidence; number + operator word → math (confidence 1.0); `understand(text)` |
| `math_solver.py` | Number words → digits, operator words → symbols, `ast` only (never `eval`), errors → `"can't do that"` |
| `fusion.py` | Every rule in 9.2, in order, plus `idle_decision()` for the 2-minute sleep. Each decision has `rule` and `reason` (for the dashboard's "rule used and why") and `say` (for `speak()`) |
| `config.yaml` | Every threshold: confidence 0.45, 28 °C, 70 %, darkness 800, 5° inside/outside, 120 s idle, LED colours, link timings and reading limits, DB path |
| `main.py` | `Core` joins everything; typed commands on the console |

### How to run

```sh
# one-time: Python 3.11 venv (plan section 7)
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

# with the fake Dost
python app/main.py --sim

# with the real Dost (port is found automatically; --port COM5 to force it)
python app/main.py

# tests
python -m pytest

# rebuild the sample database for the dashboard
python app/simulator.py
```

Example session (`--sim`):

```text
> what is 12 times 7
  math (1.00) -> rule math_ok: face=happy text='12 x 7 = 84' [3 ms]
  says: 12 times 7 is 84
  why: math solved
```

Firmware: see `firmware/README.md` (`arduino-cli compile --fqbn esp32:esp32:esp32 firmware/dost`).

---

## 2. What Part 2 must build

| Piece | Plan section | Where |
|---|---|---|
| Whisper speech-to-text | 8, step 1 | `app/stt.py` (`transcribe`) |
| Voice test recordings (60) | 10 | `tests/voice_set/` |
| Weather lookup with saved backup | 8, step 3b | `app/weather.py` (`get_weather`) |
| Laptop speaking the answers | 1, 11 | `app/speak.py` (`speak`) |
| Voice wiring in the main program | 9.1, 9.3 | `app/main.py`: `_on_touch`, `_on_audio` (marked `PART 2`) |
| FastAPI server, incl. audio upload | 9.4 | `api/server.py` |
| API demo script | 9.4 | `api/client.py` |
| Streamlit dashboard (Live, Controls, Analytics) | 9.5 | `dashboard/` |
| CSV export | 9.5 | dashboard Controls tab |
| The .exe and `run_dashboard.bat` | 9.6 | `build/` |
| Error log, no-internet and unclear-speech handling | Day 7 | |
| Final README | 12 | `README.md` |

## 3. The placeholders and the signatures they must keep

All three currently raise `NotImplementedError`. Keep the names and signatures exactly
(they are in `docs/contracts.md`):

```python
# app/stt.py
def transcribe(audio) -> str            # WAV path or 16-bit mono PCM bytes at 16 kHz; "" if silent

# app/weather.py
def get_weather() -> dict               # {"temp","code","desc","time","cached","age_min"}

# app/speak.py
def speak(text: str) -> None
```

`get_weather()` keys are used by `fusion.py`: `temp` (°C outside), `code` (WMO code
from Open-Meteo: 0–1 → happy, 2–48 → neutral, 51+ → sad, outside above 28 °C → hot),
`desc` (short words shown on screen, e.g. "Clear"), `cached` and `age_min` (spoken as
"This is from N minutes ago").

## 4. How `main.py` calls them

`Core` wraps each call, so the program runs before Part 2 exists:

| Call | Where | If it raises `NotImplementedError` | Other exceptions |
|---|---|---|---|
| `weather.get_weather()` | `Core.get_weather()`, only for the `weather` command | warns once, decision rule `weather_unavailable` | logged, same rule |
| `speak.speak(say)` | `Core.say()`, on a background thread after each command | warns once | logged |
| `stt.transcribe(audio)` | `Core.transcribe()` (not called yet) | warns once, returns None | logged, returns None |

Voice wiring to add in Part 2 (both hooks are in `main.py` and only log for now):

1. `_on_touch()` → call `self.listen(3)`, which sends `{"id":N,"cmd":"listen","sec":3}`.
   Dost acks, records, then sends `{"t":"audio",...}` + the bytes.
2. `_on_audio(pcm, rate)` runs on the link's reader thread. Note
   `t0 = time.monotonic()` (end of speech), then hand off to another thread
   (don't block the reader) that does `words = self.transcribe(pcm)` and
   `self.handle_text(words, source="dost_mic", t0=t0)`. Empty words → reply
   "I didn't hear anything" (plan, step 1).
3. Laptop mic: record with `sounddevice`, then the same `transcribe` → `handle_text`
   with `source="laptop_mic"` and `t0` at the end of the recording.

For the API: `Core.handle_text(text, source="api")` returns a dict with
`heard, command, confidence, answer, face, text, say, rule, reason, led, servo, buzz,
response_ms, error`. `Core.state()` returns `connected, reading, face, text, led,
servo, buzz, rule, reason, asleep` (for `/state`). `Core.listen()` is `/listen`.
`fusion.decide(command, confidence, answer, reading, cfg, weather=...)` is
`/decision`. `Core.db.recent_interactions(n)` is `/history`. `Core.link.connected`
and `Core.link.last_reading` are for `/health` and the dashboard's red bar.
`handle_text` holds a lock, so API and voice commands run one at a time.

Imports: the code uses package imports (`from app import intent`); `main.py` puts the
repo folder on `sys.path`. `api/server.py` should do the same, then
`from app.main import Core, load_config`.

## 5. Small decisions where the plan was silent

- **Rule order for weather:** the plan lists "Weather" before "Weather, room above
  28 °C", but with first-match-wins the hot rule could never fire. The hot-room rule is
  checked first.
- **"unknown" command:** handled like low confidence (confused face, double beep,
  "Can you say that again?"), so "play music" asks you to repeat (break-it test).
- **"Sleepy-happy face"** (greeting in a dark room) is not an allowed face value, so it
  uses `sleepy` with the text "Hi :)", a dim white light and no beep.
- **Lights not given in the plan** (math, emotion, greeting, low confidence) are off
  (`[0,0,0]`), so an old colour doesn't stay on.
- **Room status face:** hot → `hot`, humid → `neutral`, comfy → `happy`.
- **Emotion:** hot is checked before dark. If no face word is found, `neutral`.
- **Weather unavailable** (placeholder or no data at all): confused face, double beep,
  "No weather".
- **Darkness level** is 800 of 4095 on the LDR (higher = brighter). Calibrate it in
  the real room and change `room.dark_light` in `config.yaml`.
- **React fields left out** leave that part of Dost unchanged; the laptop always sends
  `face`, `text` and `buzz`, and `led` from every rule.
- **Listen:** Dost acks when the listening face is shown, records, then goes back to
  the face it had. `sec` is limited to 1–5.
- **DHT failure:** Dost sends `null` temp/hum with `"ok":false`; the laptop keeps the
  last good values. The light value is only checked for being a number.
- **Touch:** `touchRead(4) < 30` twice in a row (50 ms apart). Tune
  `TOUCH_THRESHOLD` in `config.h` for your pad.
- **Times in the database** are local time ISO 8601 with milliseconds
  (`2026-12-15T17:20:01.123`). `response_ms` for typed commands runs from receiving the
  text to Dost's ack. With Dost not connected the command is logged with
  `error="Dost not connected"` and no response time.
- **Idle sleep** is logged as an interaction with `source="idle"` and
  `rule="idle_asleep"`, and only once until the next command.
- **Port detection** matches USB vendor IDs of the common ESP32 USB chips.
- **`.gitignore`:** `data/dost.db` and SQLite `-wal`/`-shm` files are ignored;
  `data/sample.db` is committed. Use `git add -f data/dost.db` for the hand-in logs.
  `build/work/` is ignored for PyInstaller's work folder; the `build/` folder itself is
  tracked for `dost.spec`.
- `app/__init__.py` makes `app` a package so the API and tests can import it.
- `tests/conftest.py` adds the repo folder to `sys.path` and gives tests the config.

## 6. Test status and known issues

**Tests: 195 passed** (`python -m pytest`, about 100 s; the intent tests load the model).

| File | Covers |
|---|---|
| `tests/test_math_solver.py` | 40 math cases (35 sums + 5 errors such as "five divided by zero"), no-eval checks, math shortcut |
| `tests/test_number_words.py` | Number words, operator words and symbols |
| `tests/test_intent.py` | Every command type on sentences not in `intents.yaml`, unknown/mumble, empty text, answers |
| `tests/test_fusion.py` | Every rule in 9.2 plus idle sleep, and that every React message uses allowed values |
| `tests/test_messages.py` | Broken and invalid lines, out-of-range readings, ack, ids, unknown face/cmd, sound clip, touch, unplug and replug within 5 s, callback errors, offline face |

**Firmware:** compiles with arduino-cli 1.6.0, core `esp32:esp32@3.0.0`, FQBN
`esp32:esp32:esp32` (27 % flash, 6 % RAM). **Not yet uploaded or tried on the real
board**: no board was connected. First things to check on hardware: face drawing
positions, the touch threshold, the darkness level, and mic volume (`AUDIO_SHIFT`).

**Known issues / notes**

- The newest ESP32 core is 4.x; the plan says 3.x, so install `esp32:esp32@3.0.0`.
- The first run downloads all-MiniLM-L6-v2 (about 90 MB) from Hugging Face. For the
  offline .exe (9.6), save it in a `models/` folder and set `intent.model` in
  `config.yaml` to that folder (a local path wins over the model name).
- On Windows, `huggingface_hub` warns about symlinks; it is harmless. Set
  `HF_HUB_DISABLE_SYMLINKS_WARNING=1` to hide it.
- The Windows console may show `°` as a strange character; the screen text and
  database are fine (UTF-8).
- Response times with the simulator are near 0 ms because the fake Dost acks at once.
- `requirements.txt` pins `torch==2.15.0+cpu` and adds the PyTorch CPU index, so
  `pip install -r requirements.txt` works on its own.

---

## 7. Part 2 status (16 December 2026)

### What was built

| Piece | File | State |
|---|---|---|
| Speech-to-text, laptop mic recording | `app/stt.py` | Tested with real Whisper |
| Weather with saved backup | `app/weather.py` | Tested with the real service and offline |
| Speaking | `app/speak.py` | Runs with the Windows voice |
| Voice flow (touch → listen → clip → transcribe → understand → rules → react → speak), laptop mic, error log | `app/main.py` | Tested with the fake Dost |
| API, all 7 endpoints | `api/server.py` | Tested |
| API demo script | `api/client.py`, `api/samples/` | 7 of 7 requests answered |
| Dashboard: Live, Controls, Analytics | `dashboard/app.py` | Checked in a browser: connected, disconnected, program stopped, both CSV exports |
| .exe settings and dashboard launcher | `build/` | Builds and runs, see below |
| Setup and usage | `README.md` | Done, except the wiring photo |

Not changed: the message format, API addresses, database tables, function signatures and
the firmware.

### Tests

`python -m pytest`: **253 passed, 0 failed, 0 skipped** (195 from Part 1, the rest new).

| New file | Covers |
|---|---|
| `tests/test_weather.py` | Fresh answer, saving, offline with age, bad replies, broken or missing saved file |
| `tests/test_stt.py` | Silence, hum, volume, Whisper settings, WAV conversion, unreadable audio (Whisper itself is replaced) |
| `tests/test_api.py` | Every endpoint on the fake Dost, good and bad requests, unplugged, touch, both mics |

`tests/test_messages.py` has one new test, for the link fix below.

**Measured on this laptop with the fake Dost** (not the plan's section 10 numbers, which
need the real device and voices): spoken commands 1.2 to 2.9 s from end of speech to ack;
50 typed math calls through the API, 6 ms on average, 13 ms slowest.

### Part 1 bug that was fixed

`link.py` threw away its buffer above 65536 bytes even when it held a complete message. A
3-second clip is 96000 bytes, so a clip that arrived in one read was lost. It now only
drops data that has no line end.

### The .exe

Built successfully on Windows 11 with PyInstaller 6.22.3: `dist/dost/dost.exe`, 1.2 GB with both
models. Run with `--sim`, downloads blocked and the model cache hidden, it answered 7 of 7 demo
requests and both Listen calls. Not yet tried on a second laptop or with the real Dost.

PyInstaller needs one data file beyond the plan's list (`kernels`, which comes with
transformers); without it the .exe builds but crashes at start. The dashboard is not
inside the .exe.

### Commands

```powershell
python app/main.py --sim            # fake Dost; the API starts with it
python app/main.py                  # real Dost
build\run_dashboard.bat             # dashboard, in a second window
python api/client.py                # API demo, in a second window
python -m pytest
pyinstaller build/dost.spec --noconfirm --distpath dist --workpath build/work
```

### Decisions where the plan was silent

- **Silence:** `transcribe()` returns `""` as in the contract, and Dost then says "I didn't
  hear anything" (confused face, double beep, rule `nothing_heard`). The screen shows
  "Didn't hear anything", because the full sentence is one character too long for it.
- **Which mic:** `voice.mic` in `config.yaml` (`dost` or `laptop`) sets what touching the
  pad records from. This is the backup if Dost's own mic is noisy or dead.
- **Response time** starts when the recording ends. Dost sends sound while recording, so
  that is when the last byte arrives. For `/infer/audio` it starts after the upload.
- **Failed voice** (no mic, Whisper error): Dost asks you to repeat and the reason is
  logged in `interactions.error`.
- **Hum:** everything below 80 Hz and narrow bands at 100 and 150 Hz are removed (50 Hz
  mains). "Almost silent" is `stt.silence_rms` in `config.yaml`.
- **`POST /listen`** takes an optional `{"mic": "dost" | "laptop", "sec": 1-5}`. It answers
  at once; the result appears in `/state` and `/history`.
- **`POST /infer/audio`** takes the WAV as a form upload named `file`, 10 MB at most.
- **Dost unplugged:** typed and audio commands still answer, with
  `"error": "Dost not connected"`. `/listen` gives 503.
- **`GET /health`** also gives the database path, so the dashboard reads the right file
  when the .exe is running. `"degraded"` means Dost or the speech model is missing.
- **Addresses:** API on 127.0.0.1:8000 (`api` in `config.yaml`), dashboard on localhost.
  Neither can be reached from other computers.
- **Chart 1** is two charts with one time axis each, because °C and % are different scales.
  It shows the last day of readings as one point a minute.
- **Files made while running:** `data/weather.json` and `data/error.log`, both ignored by
  Git.
- **Sample clips** in `api/samples` are made with a text-to-speech voice. They are not voice
  recordings and must not be counted in the accuracy test.

### Not tested on the real hardware

No board was connected. Still to check: firmware upload, finding the port, touch → clip →
answer with Dost's own mic, mic volume, unplug and replug, and response time. Without a
board the program starts, reports "disconnected" and keeps trying.

### Known issues

- Whisper can hear words in background talk or noise, and noisy clips can take longer than
  4 seconds (one took 6.8 s). If that happens often, raise `stt.silence_rms` or switch
  `stt.model` to `tiny.en`.
- The laptop mic also hears the laptop speaking. Wait until it has finished.
- "Dost" is sometimes heard as "dust". The command is still understood.
- Typed commands sent during a 3-second recording may log "no ack from Dost", because the
  real device does not read commands while it records.
- A weather command can take up to 3 seconds longer when the service is slow.

### Still to do by hand

1. Upload the firmware and do the hardware checks above.
2. Calibrate `room.dark_light`, `TOUCH_THRESHOLD` and `AUDIO_SHIFT`.
3. Add the wiring photo to `README.md`.
4. Record the 60 voice clips (`tests/voice_set/`) and measure the section 10 targets.
5. Try the .exe on a second laptop.
