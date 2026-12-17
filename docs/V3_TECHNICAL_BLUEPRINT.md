# Dost V3: technical blueprint

Status: proposal, waiting for approval. Nothing here is built. Audit item numbers refer to
section 5 of `V3_CURRENT_STATE_AUDIT.md`. Outside facts were checked on 17 December 2026;
sources are in section 12.

## 1. Decisions at a glance

| Topic | Recommendation | Main reason |
|---|---|---|
| Architecture | Keep one Python process; add a companion state layer inside it | One owner of the USB port and of the truth |
| Live updates | Server-Sent Events, with REST for commands | One-way data, built into the installed FastAPI, safer by default than WebSockets |
| Frontend | React 19, TypeScript, Vite 8, CSS Modules, Motion | Small, typed, no template look |
| Avatar | Layered SVG driven by pose values | Smooth change between any two expressions |
| Desktop | Local web app first, then a `pywebview` window | Same process, no Rust toolchain |
| OLED animation | Drawn by code in the firmware | Almost no memory; no extra serial traffic |
| Voice | Listening test first; **Kokoro** is the lead candidate, Kitten 0.8 the challenger, Piper the fast fallback | No engine can be chosen honestly without hearing it on this laptop |
| Streamlit | Keep until the parity checklist passes | Nothing disappears |

## 2. Architecture

```text
 React (browser, later a desktop window)
   |  GET /events (SSE: snapshot, then changes)      |  REST: commands, history, settings
   v                                                 v
 FastAPI  --------------------------------------------------------------  serves web/dist
   |                         same Python process
   v
 CompanionState  <--- claims --- Core (voice, text, music, touch, light, idle director)
   |   arbiter picks the winner, adds a sequence number
   +--> event bus --> every SSE client
   +--> device sync --> link.py --> ESP32 (OLED, LED, buzzer)
   +--> speech player (start, loudness, end)
```

New Python modules, each with one job:

| Module | Job |
|---|---|
| `app/companion.py` | State, claims, priority arbiter. Pure logic with an injected clock, so it is easy to test |
| `app/events.py` | Thread-safe bus between Core's threads and the API's event loop |
| `app/idle.py` | Idle director: decides when Dost looks around or turns smug |
| `app/device_sync.py` | Turns the winning state into React messages; resends after a reset |
| `app/voice/` | Engine interface, phrase cache, player |
| `app/settings.py` | Approved settings changes, saved to `data/settings.json` over `config.yaml` |

`fusion.py`, `intent.py`, `math_solver.py`, `jokes.py`, `weather.py`, `stt.py` and `db.py`
stay. `main.py` shrinks, because the timer checks for settling, light and music become claims.

### Options considered

| Option | For | Against | Verdict |
|---|---|---|---|
| Local web app served by FastAPI | No new runtime; works today in any browser; easiest to develop | Looks like a browser tab | **Stage 1** |
| `pywebview` window | Same Python process; uses the WebView2 already installed here; BSD licence; supports PyInstaller | Needs `pythonnet`; its window must own the main thread, where the console loop runs now | **Stage 2** |
| Tauri | Polished installer and small shell | Needs Rust and Microsoft C++ build tools (neither used here; Rust is not installed), and Python would still ship as a second program. Dost is already 1.16 GB because of its AI models, so a small shell saves little | Not now |
| Electron | Familiar | Adds a whole browser to a laptop with about 5 GB of free memory during this session | No |

## 3. State and events

### 3.1 State

```jsonc
{
  "seq": 1042,                         // goes up by one on every change
  "activity": "speaking",              // idle | listening | thinking | speaking
  "expression": "happy",               // the winning face
  "text": "12 x 7 = 84",               // line on the OLED
  "led": [0, 200, 0],
  "source": "answer",                  // which claim won
  "rule": "math_ok", "reason": "math solved",
  "asleep": false, "joke_waiting": false,
  "speech": {"id": 88, "text": "12 times 7 is 84", "duration_ms": 2200},
  "music": {"playing": true, "track": "...", "artist": "...", "image": "...",
            "progress_ms": 61000, "duration_ms": 201000, "problem": null},
  "device": {"connected": true, "synced": true, "port": "COM3", "firmware": "3.0.0",
             "last_ack_ms": 62, "last_touch": "2026-12-17T21:55:31"},
  "sensors": {
    "temp":  {"value": null, "status": "invalid", "age_s": 1},
    "hum":   {"value": null, "status": "invalid", "age_s": 1},
    "light": {"value": 862,  "status": "valid",   "age_s": 1}
  }
}
```

Every present `/state` field stays, so Streamlit keeps working during the migration.

### 3.2 Priority

Each part of the program makes a **claim**: a layer, a face, and an optional end time. The
highest active layer wins. When a claim ends, whatever is below it shows again by itself.

| Layer | Example | Ends |
|---|---|---|
| 100 Listening | Touch, Listen button | The clip arrives, or a timeout |
| 90 Thinking | Transcribing, waiting for weather | The answer is ready |
| 80 Answer | Happy, sad, angry, laugh, confused, errors | Speech has ended **and** 2 s have passed (at least 5 s in total) |
| 70 Manual | A face chosen in Device controls | Chosen time, 30 s by default |
| 60 Joke question | Waiting for "what?" | 60 s, or any command |
| 50 Waking up | "I AM AWAKE!" | 5 s |
| 40 Music | Spotify is playing | Playback stops |
| 30 Sleep | The room is dark | Light returns, or a command |
| 20 Idle moment | Smug, curious, looking around | 2 to 3 s |
| 10 Rest | Neutral | Never |

- **Speaking is not a face.** It moves the mouth of whichever face is showing, so Dost can be
  happy and speaking.
- **Offline is not a claim.** The firmware shows it when the laptop has been silent for 10 s. In
  React it means the program cannot be reached. With only the USB unplugged, the virtual Dost
  still answers and shows a loose plug.
- Music above sleep matches present behaviour.
- A new claim on the same layer replaces the old one. Idle moments can only start when nothing
  above layer 20 is active, and any higher claim cancels them at once.

### 3.3 Events

| Event | Sent when | Main content |
|---|---|---|
| `snapshot` | On connecting, and after a gap | The whole state |
| `state` | Any change of winner, activity, music or device | The changed sections |
| `reading` | Once a second | Sensors with validity |
| `interaction` | A command has been answered | One history row |
| `speech.start`, `speech.end` | Playback really starts and stops | Text, length, loudness curve |
| `touch` | The pad is touched | Time |
| `problem`, `problem.cleared` | Microphone, speaker, Spotify, weather, serial | Code and a plain sentence |
| `settings` | A setting changes | The new values |

Rules:

- **Order:** every event carries `seq`. On a gap the client asks for a new snapshot and never
  guesses.
- **Reconnecting:** the browser reconnects by itself and always receives a snapshot first. After
  3 s without a connection the avatar goes offline.
- **Slow clients:** each has a queue of 100 events. If it overflows it is cleared and a snapshot
  is sent. A slow browser can never delay the device.
- **Checking:** events and replies are Pydantic models. TypeScript types are generated from
  FastAPI's OpenAPI description, so a mismatch fails the build.
- **No decisions in React.** It sends intentions ("play", "listen", "be angry") and draws state.
- **Stopping:** open event streams must be ended before Uvicorn shuts down, or closing the
  program will hang. This gets its own test.

### 3.4 Why not WebSockets

The server does nearly all the talking, and commands already have REST routes. SSE support is
part of FastAPI since 0.135; version 0.168.1 is installed. Browsers also keep other websites
from reading an event stream unless the server allows it, while a WebSocket needs its own
origin check. The cost is a limit of about six connections per browser, which matters only with
many Dost tabs open. WebSockets become the right choice if React ever streams microphone audio.

### 3.5 Keeping the device in step

1. `device_sync` remembers what the OLED should show.
2. On `boot`, on reconnecting, or after a missed acknowledgement, it sends the full current face
   again (audit item 3).
3. After opening the port it ignores input until the `boot` message or 1.5 s have passed,
   whichever is first, and drops identical lines arriving faster than 20 a second. Touches
   within 3 s of the last one are ignored (audit item 2).
4. Only a changed winner causes a serial message. Animation never does.

## 4. Serial protocol, version 2

Everything is an addition. Old firmware keeps working: it shows neutral for unknown faces and
ignores unknown fields.

| Addition | Example | Use |
|---|---|---|
| Version in `boot` | `{"t":"boot","fw":"3.0.0","proto":2}` | The laptop knows what the board can do |
| New faces | `smug`, `curious`, `thinking` | Personality |
| `talk` | `{"id":9,"face":"happy","talk":2200}` | Moves the mouth for that long, then stops by itself |
| `ok` covers 0/0 | `"temp":null,"hum":null,"ok":false` | Honest readings |

The laptop also sends text as UTF-8 rather than `\uXXXX`, limits each line to 383 bytes, and
sends no title with the music face, which does not show one (audit item 10). The OLED font
covers Latin letters only, so other scripts appear in React but not on the device.

`docs/contracts.md` must be updated in the same commit, with the team's agreement.

## 5. OLED animation

### 5.1 What the hardware allows

| Fact | Value |
|---|---|
| Screen | SSD1306, 128 x 64, one bit per pixel |
| Drawing | U8g2 full buffer: 1024 bytes, already allocated |
| Time to send one frame | At least 23 ms (1024 bytes x 9 bits at 400 kHz), so roughly 25 to 30 ms |
| Present animation rate | 10 frames a second for music and laugh, confirmed on the device |
| Free | 73 % of program flash, 94 % of RAM |

Ten frames a second uses about a quarter to a third of the main loop. **Stay at 10; 12 is the
practical ceiling.** Touch is checked every 50 ms, so it stays responsive.

**Drawn by code or stored frames?** Twenty stored frames would take 20 KB of flash, which would
fit. Drawing by code is still better: it needs no storage, it can begin and end smoothly, and
changing the look means editing numbers.

**Flicker:** every frame is prepared in memory and sent once, as today. The screen is never
cleared separately.

### 5.2 Music listening face

This layout was drawn at real resolution in a throwaway sketch to check that it reads clearly.
It has not run on the device.

| Part | Drawing |
|---|---|
| Head sway | Whole face moves left and right by 5 px on a sine curve, one cycle every 2 s |
| Tilt | One ear cup rises 3 px while the other drops; eyes follow by 1 px |
| Headband | Three nested arcs, radius 34, centred over the face |
| Ear cups | Rounded boxes, 10 x 22 px, 30 px either side of centre |
| Eyes | Closed and happy: upward arcs, 16 px wide, 3 px thick |
| Mouth | Small smile |
| Notes | One per side. Columns 1 to 14 and 113 to 126 stay free at full sway. They rise from y 46 to y 2 in 3 s with a 2 px wobble, at different times |

- **Start (0.5 s):** eyes close, and the headphones drop onto the head over five frames.
- **Stop (0.4 s):** no new notes appear, the headphones lift off, then the next state shows.
- This replaces the present rolling eyes and bars. The bars looked like a sound meter, which Dost
  cannot honestly offer.

**Is Spotify's information enough?** Yes for play, pause, track and position. No for rhythm:
tempo and audio analysis have been closed to new apps since November 2024. The sway is therefore
a fixed, relaxed speed and must not be described as following the music.

**Timing:** commands through Dost are immediate. Changes made in the Spotify app show within one
check, 5 s while playing.

### 5.3 Smug and idle life

Also sketched at real resolution: flat upper lids, pupils sliding to one side, one raised
eyebrow, and a lopsided smirk.

```text
 rest (neutral) --15 s quiet--> may play an idle moment
   look around  every 8 to 20 s    eyes move 4 px, about 1 s
   curious      on a light change  one eye larger, about 2 s
   smug         every 45 to 120 s  2.5 s
 any higher claim: idle moment ends at once
```

- **The laptop decides when**, so both bodies do it together. The firmware and React each draw
  it. Small eye movements and blinks are local.
- Never two smug looks in a row, and none within 10 s after an error.
- A right maths answer may end with a smug look. That is where it feels most deserved.
- Idle moments are not written to the history table; they would bury real commands.
- **Changing faces:** a 120 ms blink hides the switch between calm faces. Listening and answers
  switch at once, so nothing feels slower. For calm faces the acknowledgement is sent when the
  change begins.
- The breathing movement is 1 px up and down every 4 s, sent only when it changes.

**The room must be calibrated first.** With `dark_light: 1700`, dim evening light (about 865)
counts as dark, so Dost would sleep through most of this. V3 uses two thresholds, sleep below one
and wake above a higher one, set by a short guided calibration in Settings.

**Resting face:** today Dost rests with a smile and a green light. The brief asks for neutral.
Recommended: neutral with the light off. This changes Saad's recent behaviour, so it is listed
as a decision.

### 5.4 Limits that stay

While Dost records, his screen is still for 3 s because recording occupies the firmware. The
virtual avatar shows a countdown meanwhile. Redrawing during recording might fit between sound
buffers, but a mistake would damage the voice clip, so it is not planned.

## 6. React application

| Choice | Alternatives | Reason |
|---|---|---|
| React 19.3, TypeScript | | Requested; types protect the API contract |
| Vite 8 | | Needs Node 20.19+ or 22.12+; Node 26 is installed here |
| CSS Modules with design tokens | Tailwind 4.3 (also MIT) | A drawn scene and few repeated blocks. Tailwind would work; it would save little here |
| Motion (MIT) | Hand-written springs | Good spring values for the avatar and for panels |
| Small own store fed by SSE | Zustand, Redux | One live object from one source |
| TanStack Query for REST | Hand-written fetching | History, charts and settings need caching and retry |
| uPlot for lines, HTML for bars | Recharts | Light, and able to show gaps in bad data |
| Vitest, Testing Library, Playwright | | Units, components, whole flows |

Exact versions are pinned when the frontend is created. No package was installed for this study.

```text
web/
  src/app/        shell, routes, scene
  src/live/       event client, store, generated API types
  src/avatar/     rig, poses, behaviours, state mapping
  src/features/   conversation, device, room, music, history, settings
  src/design/     tokens, fonts (bundled), basic controls
```

In development Vite forwards API calls to port 8000. In use, FastAPI serves the finished files
from the same address, so no cross-origin access is opened. The built files are not committed;
`.gitignore` already covers `dist/`.

### 6.1 Screens

| Screen | Content |
|---|---|
| Home | The scene with Dost, what he is doing, greeting, latest exchange, song, quick actions |
| Conversation (panel) | History, typed or spoken marker, heard text with confidence, rule and reason, errors, stop button |
| Room | Three readings with validity, day chart with gaps, calibration |
| Music | Artwork, search list, play, pause, next, account, problems in plain words |
| Device | Faces, message, light, buzzer, sleep, wake, diagnostics |
| Journal | Interactions, response times, usage, CSV export |
| Settings | Voice, behaviour, audio devices, Spotify, logs, health |

### 6.2 New and changed routes

| Route | Purpose |
|---|---|
| `GET /events` | Live stream |
| `GET /readings`, `GET /analytics` | Charts without direct database access |
| `POST /device/react`, `/device/sleep`, `/device/wake` | Manual controls through layer 70 |
| `GET` and `PATCH /settings` | Approved keys only, with limits checked |
| `GET /audio/devices`, `POST /voice/preview`, `POST /voice/stop` | Voice and sound |
| `GET /spotify/search` | Up to 10 results, Spotify's limit since February 2026 |
| `GET /logs`, `GET /export/{table}` | Diagnostics and CSV |
| `POST /infer/text` gains `source` | Separates the dashboard from scripts (audit item 11) |

**Origin check:** every route that changes something, and `/events`, accepts only Dost's own
address, plus the Vite address in development (audit item 4). Spotify's login return is the one
exception, protected by its existing `state` value. The PKCE code itself is not touched.

**Spotify limits:** quotas are unpublished. Checks run every 5 s while playing and every 20 s
otherwise, obey `Retry-After`, and stop on `QUOTA_EXCEEDED` with a visible message. The network
call moves outside the command lock (audit items 7 and 8).

### 6.3 Sensor validity

| Status | Meaning | Shown as |
|---|---|---|
| `valid` | Fresh and plausible | The value |
| `invalid` | Failed or impossible reading, including humidity of exactly 0 | "Sensor problem", no number |
| `missing` | Never received | "No reading yet" |
| `stale` | Older than 10 s | Last value, greyed, with its age |
| `disconnected` | USB is unplugged | "Dost is unplugged" |

Temperature of 0 °C alone stays valid. Invalid readings are stored as empty, not as 0. Existing
0/0 rows are skipped by queries and **not deleted**. A light sensor that has come loose reads
close to 0, which looks the same as a dark room; software cannot tell them apart.

## 7. Virtual avatar

### 7.1 Technology

| Option | Look | Flexibility | Licence and cost | Verdict |
|---|---|---|---|---|
| **Layered SVG and pose values** | Crisp, exactly our character | Any state blends into any other; edited in the repository | Our own work | **Recommended** |
| Rive | Excellent | Visual state machines | Runtime MIT; free-plan exports show a Rive splash screen, $9 a seat a month without | Strong second choice if an animator joins |
| Lottie | Good for fixed clips | Weak blending; every change goes back to the design tool | Open player | No |
| CSS only | Limited | Hard to maintain with 15 states | Free | No |
| Canvas or WebGL | Highest ceiling | Most code; poorer accessibility | Free | Not needed |

### 7.2 Rig

A pose is a set of about 20 numbers: eye height, width, curve and lid angle; pupil x and y; brow
height and angle; mouth width, curve, openness and skew; head x, y and tilt; arm angles;
headphone position; glow. Each expression is one pose. Springs move the current numbers towards
the target, so no transition has to be drawn by hand.

```text
final pose = expression pose          from backend state
           + activity                 listening lean, thinking look, mouth from speech loudness
           + local life               breathing, blinking, glances
           + pointer attention        small, only at rest
```

The lower lines can add to the first one but never replace the expression.

| State | Virtual Dost | OLED |
|---|---|---|
| Neutral | Open eyes, slight smile | `neutral` |
| Blinking | Every 3 to 6 s, sometimes double | Same, own timing |
| Happy | Curved eyes, small bounce | `happy` |
| Sad | Low brows, head down | `sad` |
| Sleepy | Eyes shut, slow breathing, lamp dims | `sleepy` |
| Confused | Uneven eyes, head tilt | `confused` |
| Listening | Leans in, large eyes, countdown ring | `listening` |
| Speaking | Mouth follows the real loudness of his voice | Present face with `talk` |
| Laughing | Shakes, eyes squeezed | `laugh` |
| Angry | Slanted brows, puffed cheeks, short | `angry` |
| Curious | One eye wider, leans towards the change | `curious` (new) |
| Smug | Half-closed eyes, side glance, smirk | `smug` (new) |
| Music | Headphones, sway, notes, same 2 s cycle | `music` (new drawing) |
| Offline | Screen dark with crosses, slumped | `offline` |
| Thinking | Looks up, three dots | `thinking` (new) |

`hot` and `joke` already exist on the device and are kept in both.

**Speed target:** 60 frames a second on this laptop's Intel UHD 620 with under 10 % of one core at
rest; full stop when the window is hidden. With reduced motion, poses fade and do not move.

**In step, honestly:** both bodies get the same event, and the device confirms in about 60 ms.
That is in step to the eye. They do not share single frames.

## 8. Voice

### 8.1 What was compared

None of these engines was installed or heard. The speed figures come from other people's
machines, and **no engine's page describes a child-like voice.**

| Engine | Quality and character | Speed evidence | Size | Licence | Fit |
|---|---|---|---|---|---|
| Windows voice (now) | Plain; the robot effect hides little | 150 to 400 ms a sentence, measured here | 0 | Part of Windows | Last fallback |
| **Kokoro 82M** through `kokoro-onnx` 0.6.1 | Best-regarded small model; 54 voices; a voice can be given as a style table, so mixes are possible | One test: 0.64 s of work per second of speech, unknown machine. May be too slow here | About 300 MB, or 80 MB reduced | Weights Apache 2.0, code MIT | **Lead candidate** |
| **Kitten TTS 0.8** | Light, eight expressive voices; speed setting | Reports disagree strongly | 25 to 80 MB | Weights tagged Apache 2.0 | **Challenger** |
| Kitten TTS 2 | 115 voices, emotion tags (beta) | Claims real time on CPU | 4 to 954 MB | Own licence: notice file and "Powered by KittenML"; registration if commercial | Watch |
| Piper 1.9.2 | Clear, a little flat; length and variation settings | Fastest in one 2026 comparison | 35 MB plus voice | Engine GPL 3; each voice separate | **Fast fallback** |
| Pocket TTS | Natural, streams, can follow a sample voice | About 6 times real time on an Apple M4, 2 cores | 100 M parameters | Code MIT, weights CC BY 4.0 behind an accepted agreement | Interesting; uses the PyTorch already installed |
| Supertonic 3 | Good, laugh and sigh tags | Fast | 99 M parameters | OpenRAIL-M | **No:** repository archived September 2026 |

`kokoro-onnx`, Kitten 0.8 and Piper all turn text into sounds with eSpeak NG or the
`phonemizer` package, whose licences were not read in this study. Both are generally published
as GPL 3. That does not affect running Dost here. It matters when an .exe is shared, and Dost
has no licence of its own yet.

### 8.2 How to decide

A listening test, with the installs approved first. Same 12 lines for each engine: greeting,
joke, punchline, maths, weather, song title, error, and so on.

| Measure on this laptop, with Whisper loaded | Needed |
|---|---|
| First sound for a new short sentence | 700 ms or less |
| Work per second of speech | 0.5 s or less |
| Extra memory | 400 MB or less |
| Understandable | Every line, first time |
| "Is this Dost?" | Hadi and Saad, scored without knowing the engine |

Kokoro leads on quality, but speed decides. If it fails, the faster challenger that scores best
wins.

### 8.3 Making the character

1. **Choose a young, light voice** first. No effect can rescue a wrong one.
2. **Small shift upward**, 2 to 3 semitones, keeping the speech tempo. The present method speeds
   up the whole sound, which causes the "chipmunk" effect.
3. **Light robot layer:** faint doubling and a narrow speaker-like tone, mixed low.
4. **Dost's chirps:** tiny generated sounds before some lines: up for hello, down for sorry, a
   giggle for jokes. They carry much of the robot feeling and cost nothing.
5. **Delivery styles:** each kind of line sets speed, pause, pitch and chirp.

| Line | Delivery |
|---|---|
| Greeting | Quick, rising, bright chirp |
| Joke | Slower question, a pause, fast punchline, giggle |
| Ordinary answer | Even, clear |
| Music | Relaxed |
| Notification | Two-note chirp, short sentence |
| Error | Softer, slower, small falling chirp |

**Phrase cache:** most of Dost's lines are fixed, such as greetings, errors and all 12 jokes.
They are made once and saved, so they play immediately whatever the engine's speed. Only maths,
weather, room and song names are made live.

**Player:** playback moves from `winsound` to `sounddevice`, already a dependency. This gives real
start and end events, a stop button, a choice of speaker, and the loudness curve for the
avatar's mouth. Touching Dost while he speaks stops him and starts listening, so he no longer
hears himself (audit item 13).

`speak(text)` keeps its signature; a style is optional. If an engine fails, the next one takes
over, down to the Windows voice, and Settings says so.

## 9. Data

- Tables stay as they are in the contract. Queries ignore 0/0 rows.
- Readings are saved in groups every 5 s rather than one commit each.
- After 30 days, readings become one row a minute in an added table. This deletes detail, so it
  is off until approved.
- `data/settings.json` must be added to `.gitignore`.

## 10. Migration

```text
Streamlit on :8501  ------------------------------ still works -------------> removed last
React     on :8000        grows screen by screen -------> parity checklist -> default
REST      additions only, every old field kept
Firmware  version 2 accepts version 1 messages, and the laptop accepts old firmware
```

Going back is always possible: Streamlit stays in place until its own removal commit, and the
original flash contents are backed up outside the repository.

## 11. Risks

| Risk | Chance | Effect | Answer |
|---|---|---|---|
| The chosen voice is too slow on this laptop | Medium | High | Phrase cache, test before choosing, faster fallback |
| The avatar looks amateur | Medium | High | Approve a still drawing before animating |
| Two bodies drift apart | Medium | High | One arbiter, resync on boot, tests with the fake device, then a side-by-side check |
| The serial burst has an unknown cause | Medium | Medium | Guard in software; test another driver version only with approval |
| Spotify changes rules again | Medium | Medium | All Spotify code stays in one module; clear messages; Dost works without it |
| Rewriting `main.py` breaks behaviour | Medium | High | Existing 418 tests first; arbiter proven alongside before switching |
| Scene becomes clutter | Medium | Medium | Five objects at most; usability check |
| GPL parts in a shared .exe | Certain if those engines are used | Medium | Choose Dost's licence before release |
| Memory: models, browser and voice together | Medium | Medium | Measure at each milestone; 1.2 GB limit for the Python process |

## 12. Sources

- Spotify: [February 2026 changes](https://developer.spotify.com/documentation/web-api/references/changes/february-2026), [December 2026 changes](https://developer.spotify.com/documentation/web-api/references/changes/december-2026), [rate limits](https://developer.spotify.com/documentation/web-api/concepts/rate-limits-personal), [November 2024 closures](https://developer.spotify.com/blog/2024-11-27-changes-to-the-web-api)
- Voices: [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [Kokoro speed test](https://raw.githubusercontent.com/gauravvij/kokoro-tts-vs-supertonic-3-tts/main/results/benchmark_report.md), [Kitten TTS](https://github.com/KittenML/KittenTTS), [Kitten 2 licence](https://huggingface.co/KittenML/kitten-tts-2/blob/main/LICENSE.md), [Piper](https://github.com/OHF-Voice/piper1-gpl), [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md), [Pocket TTS](https://huggingface.co/kyutai/pocket-tts), [Supertonic](https://github.com/supertone-inc/supertonic), [2026 comparison](https://picovoice.ai/blog/on-device-tts/)
- Interface: [Vite 8](https://vite.dev/blog/announcing-vite8), [React versions](https://react.dev/versions), [Motion](https://github.com/motiondivision/motion), [Tailwind](https://tailwindcss.com/blog), [Rive exporting](https://rive.app/docs/editor/exporting), [Rive pricing](https://rive.app/pricing)
- Desktop and API: [pywebview](https://pypi.org/project/pywebview/), [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/), [FastAPI events](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
