# Dost contracts

These are the three places where our work meets (plan, section 2). Do not change
anything here without all three of us agreeing.

| Meeting point | Between | Section |
|---|---|---|
| Dost ↔ laptop messages | Maryum and Hadi | 1 |
| AI functions | Hadi and Saad | 2 |
| API and database | Hadi and Saad | 3 and 4 |

---

## 1. Messages between Dost and the laptop

- USB serial at **921600 baud**.
- Each message is **one line of JSON** ending in `\n`.
- The only exception is the sound clip: its JSON line is followed straight away by
  exactly `bytes` raw bytes of sound (or, since protocol 4, by the sound in pieces).

### Dost → laptop

| Message | Example | Sent when |
|---|---|---|
| Reading | `{"t":"s","temp":24.6,"hum":41.2,"light":2310,"ok":true}` | Every second |
| Touched | `{"t":"touch"}` | The pad is touched |
| Sound clip | `{"t":"audio","rate":16000,"bytes":96000}` | Right before the raw sound bytes |
| Done | `{"t":"ack","id":42}` | Command 42 is now showing |
| Started | `{"t":"boot"}`, since 3.0.0 `{"t":"boot","fw":"3.0.0","proto":2}` | After power-on |

Details:

- **Reading:** `temp` in °C, `hum` in %, `light` is the raw LDR value 0–4095
  (higher = brighter). If the DHT22 read fails, `ok` is `false` and `temp` / `hum`
  are `null`. The laptop skips temperature outside −10 to 60 °C and humidity
  outside 0 to 100 % and keeps the last good value.
- **Sound clip:** raw 16-bit signed little-endian mono PCM at `rate` samples a second.
  `bytes` = seconds × rate × 2 (3 s → 96000). Dost sends no other messages until
  all the bytes are sent.

### Laptop → Dost

| Message | Example | Sent when |
|---|---|---|
| React | `{"id":42,"face":"happy","text":"84","servo":"nod","buzz":"short","led":[0,200,0]}` | After each decision |
| Listen | `{"id":43,"cmd":"listen","sec":3}` | To start recording |
| Still here | `{"cmd":"ping"}` | Every 2 seconds |

### Protocol 2 (V3, not agreed by all three yet)

Only additions; a laptop or a Dost without them keeps working.

- Dost sends `"proto":2` in `boot` and in every reading, and an empty line before `boot`.
- Four more faces: `smug`, `curious`, `thinking`, `love`. The laptop sends an older face in
  their place while `proto` is missing.
- `{"id":44,"talk":2400}`: the laptop speaks for 2400 ms, so the mouth moves. `"talk":0` stops it.
- The `music` face is now headphones, a swaying head and rising notes.
- A DHT22 answer with 0 % humidity counts as a failed read (`"ok":false`).

### Protocol 3 (firmware 3.1.0): Saathi, the study personality

Only additions, like protocol 2.

- Dost sends `"proto":3`.
- Six faces with glasses: `saathi` (calm), `saathi_read` (an open book, the eyes follow the
  lines and a page turns), `saathi_think` (looking up, dots counting), `saathi_write` (a pencil
  writes a line), `saathi_smug` (a smirk, light glints on the glasses), `saathi_shock` (wide
  eyes, "!"). The book and the pencil are only drawn when there is no text.
- `transform`: the transformation, 1.8 s of spinning rings, a flash and sparkles; no text.
- The laptop sends the nearest older face while `proto` is below 3: `saathi` → `neutral`,
  `saathi_read` and `saathi_think` and `transform` → `thinking`, `saathi_write` → `curious`,
  `saathi_smug` → `smug`, `saathi_shock` → `confused`.

### Protocol 4 (firmware 3.2.0): recording until you stop talking

Only additions, like protocol 2.

- Dost sends `"proto":4`.
- Listen may carry `"quiet_ms"` and `"wait_ms"`:
  `{"id":45,"cmd":"listen","sec":8,"quiet_ms":900,"wait_ms":4000}`. Dost then records until
  you have spoken and then been quiet for `quiet_ms`, or until nothing was said for
  `wait_ms` (default 4000), and never longer than `sec` (at most 8). Without `quiet_ms`,
  Listen works as before.
- Such a recording is sent in pieces: `{"t":"audio","rate":16000,"stream":true}`, then
  pieces of a 2-byte length (little-endian, an even number) followed by that many bytes of
  the same PCM, and a length of 0 at the end. Dost sends nothing else until the end.
- Speech is judged above 300 Hz (the mic drifts slowly and the mains hum): three times louder
  than the quietest moment so far, and at least 40. The first 256 ms are not judged.
- The laptop sends `quiet_ms` only while `proto` is 4 or more, and only for Dost's own mic
  (`voice.until_quiet` in `app/config.yaml`).
- After a touch is sent, the pad must be let go before the next one counts.

### Allowed values

- `face`: `happy`, `sad`, `sleepy`, `confused`, `hot`, `neutral`, `listening`, `offline`,
  `angry`, `music`, `joke`, `laugh`
  - `music`: rolling eyes and moving sound bars while a song plays (no text shown)
  - `joke`: no face; the text fills the whole screen, wrapped over several lines
  - `laugh`: a laughing face with the text (the punchline) below it
- `servo`: `nod`, `shake`, `tilt`, `rest`, or an angle from 0 to 180
  (the current hardware has no servo: Dost accepts this field and ignores it)
- `buzz`: `short`, `double`, `alert`, `none`
- `led`: `[r, g, b]`, each 0–255
- `text`: one short line for the screen (about 21 characters fit). With the `joke` face
  it can be up to 120 characters; Dost cuts anything longer

In a React message, every field except `id` is optional. A missing field leaves that
part of Dost unchanged; send `"text":""` to clear the text line.

### What Dost does on its own

1. Power on: shows "DOST" for 1 second, then a neutral face, and sends `{"t":"boot"}`.
2. Laptop silent for 10 s: offline face and a dim blue light, until a message arrives.
3. Pad touched: sends `{"t":"touch"}`, then ignores more touches for 3 seconds.
4. Unknown command or face: shows neutral. It never crashes.
5. Sends `{"t":"ack","id":N}` once the face for command N is on screen. For Listen, the
   ack is sent when the listening face is shown, before recording starts.

---

## 2. AI functions

Only plain Python values pass between the two halves.

### Saad provides

```python
# app/stt.py
def transcribe(audio) -> str:
    """audio: path to a WAV file, or raw 16-bit mono PCM bytes at 16000 Hz.
    Returns the words heard, or "" if the clip is almost silent."""

# app/weather.py
def get_weather() -> dict:
    """Open-Meteo for Islamabad (33.68, 73.05), 3 s timeout, saved backup.
    Returns:
      {
        "temp": float,      # outside temperature, °C
        "code": int,        # WMO weather code from Open-Meteo
        "desc": str,        # short words, e.g. "Clear", "Rain"
        "time": str,        # ISO time of this answer
        "cached": bool,     # True if this is the saved answer (no internet)
        "age_min": float,   # how old the answer is, in minutes (0 if fresh)
      }
    Raises an exception only if there is no fresh answer and no saved one."""

# app/speak.py
def speak(text: str) -> None:
    """Laptop reads the text aloud."""
```

### Hadi provides

```python
# app/intent.py
def understand(text: str) -> tuple[str, float, str | None]:
    """Returns (command, confidence, answer).
    command:    "weather" | "math" | "emotion" | "room_status" | "greeting" | "music"
                | "joke" | "timer" | "unknown"
    confidence: 0.0–1.0 (closeness to the best example sentence)
    answer:     math   -> e.g. "12 x 7 = 84", or "can't do that"
                emotion -> the face asked for, e.g. "happy" (None if not found)
                music  -> "play", "play:<song>", "pause", "resume" or "next"
                others -> None"""
```

---

## 3. Database (SQLite, `data/dost.db`, WAL mode)

```sql
CREATE TABLE sensor_readings (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,     -- local time, ISO 8601, e.g. 2026-12-15T17:20:01.123
    temp    REAL,              -- °C
    hum     REAL,              -- %
    light   INTEGER            -- raw LDR value 0-4095
);

CREATE TABLE interactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL, -- local time, ISO 8601
    source      TEXT,          -- "typed", "dost_mic", "laptop_mic", "api"
    heard       TEXT,          -- words heard / typed
    command     TEXT,          -- command type
    confidence  REAL,
    answer      TEXT,
    rule        TEXT,          -- decision rule used
    face        TEXT,
    response_ms REAL,          -- end of speech (or command received) to Dost's ack
    error       TEXT
);

-- V3: the running timer, so that it survives a restart
-- timers(id, kind, total_s, ends_at): see app/db.py
```

`source` can also be `"dashboard"` and `"idle"` (Dost did it on his own).

One `sensor_readings` row a second. WAL mode is on so the dashboard can read while
the app writes.

---

## 4. API (FastAPI)

| Address | What it does |
|---|---|
| `GET /health` | Is everything running and connected |
| `POST /infer/text` | Typed command → command type, confidence, answer, face |
| `POST /infer/audio` | WAV file → the same, plus the words heard |
| `POST /decision` | Command type and readings → the decision only |
| `GET /history` | Latest commands |
| `GET /state` | Live readings, current face, LED, servo, connection |
| `POST /listen` | Start recording |
| `GET /spotify/status` | Spotify connected or not, and what's playing |
| `GET`, `POST /spotify/settings` | Read or save the Spotify app's Client ID |
| `POST /spotify/disconnect` | Forget the Spotify login (keeps the Client ID) |
| `POST /spotify/play` | `play` (optionally a `song`), `pause`, `resume` or `next` |
| `GET /spotify/login`, `/spotify/callback` | The browser login (not on `/docs`) |

Since V3, for the React interface (full description: `docs/openapi.json`):

| Address | What it does |
|---|---|
| `GET /events` | Live: `state`, `sensors`, `speech`, `interaction`, `settings` (Server-Sent Events) |
| `GET /interactions`, `/readings`, `/analytics`, `/journal` | The past: search, charts, numbers, his diary |
| `GET /export/{table}.csv` | `interactions` or `sensor_readings` as a table |
| `POST /device/react`, `/device/{clear,sleep,wake,pet}` | Control him by hand |
| `POST`, `DELETE /timer` | Start or stop a timer or focus session |
| `GET`, `PATCH /settings` | Read or change settings |
| `GET /voice`, `POST /voice/say`, `/voice/stop` | His voice |
| `GET /weather`, `/spotify/search`, `/logs` | Weather now, songs, last log lines |

Requests from other websites are refused (403). Programs without a browser are not affected.

The automatic `/docs` page is shown in the demo. `api/client.py` sends 5 typed
commands and 2 WAV files, then prints the replies.
