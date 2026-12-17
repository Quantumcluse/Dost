# Dost V3: current state audit

17 December 2026. Audited at `main` = `origin/main` = `a4d935f`.

How to read the status words:

- **Physical PASS**: seen or heard working on the real device by the user.
- **Logged**: the running program recorded it with the real device, but nobody confirmed what
  the device showed.
- **Software only**: covered by tests or code reading, never tried on hardware.
- **FAIL**: tried and not working.

Evidence comes from the code, the test suite (418 passed at this commit, on the fake Dost),
`docs/HARDWARE_VALIDATION_REPORT.md`, and the log and database of the session that was
running during this audit.

## 1. Summary

Dost is a working product with a clean separation between sensing, understanding, deciding
and showing. The Python core, the serial protocol and the tests are worth keeping. Four
things stand in the way of V3:

1. **There is no single "what is Dost doing" state.** Listening, thinking and speaking are
   not tracked anywhere, so no interface can show them.
2. **Priorities are implicit.** Which face wins is spread over four timer checks in
   `app/main.py`.
3. **The device is not resynchronised** after a reset or a replug.
4. **Dim evening light counts as dark.** The `dark_light` threshold is 1700. In 36 minutes of
   this evening's session, 7 of 2159 light readings reached it; the usual value was about 865.
   Bright light does pass (3379 woke Dost in the hardware test). So in an ordinary dim room Dost
   sleeps whenever he is idle and no music plays, and a new idle personality would rarely be
   seen until this is calibrated.

## 2. Repository

| Item | State |
|---|---|
| Branch | `main`, identical to `origin/main` |
| Other branches | `chore/gitignore-build` (`8145e48`) and `docs/repository-sync-report` (`beef95d`), both local only |
| Untracked | `docs/HARDWARE_VALIDATION_REPORT.md`, never committed, plus the five V3 documents |
| Commits on `main` | 77: SaadAhmed29 58, Quantumcluse 19 |
| Licence file | None. See section 8 |

**AI attribution:** `main` has no AI co-author trailer. `8145e48` on `chore/gitignore-build`
does. It exists only in this clone, and `main` already tracks the `build/` files that commit
was written for, so the branch can stay untouched and simply never be merged.

**People:** `docs/contracts.md` names three parties (Maryum, Hadi, Saad) and says nothing in it
changes without all three agreeing. V3 changes the protocol, the API and possibly the voice
function, so that agreement is needed. Git history shows Saad as the author of all firmware
commits.

## 3. Architecture today

```text
ESP32 (firmware/dost)                          Laptop: one Python process (app/main.py)
 sensors, touch, mic --JSON lines, PCM-->  link.py  reader + writer threads
 OLED, LED, buzzer   <-----React, Listen--     |
                                               v
                       stt.py -> intent.py -> fusion.py -> Core._react -> link.send
                       weather.py, jokes.py, spotify.py          |-> db.py (SQLite, WAL)
                                                                 |-> speak.py (own thread)
                       api/server.py (FastAPI, 127.0.0.1:8000) wraps the same Core
                                               ^
Streamlit (separate process) ---- polls REST every 1 to 3 s, and reads SQLite directly
```

Good foundations: one owner of the USB port, pure decision rules in `fusion.py`, a fake device
that makes everything testable, and an API that wraps the same `Core` object as voice.

Measured here (Intel i5-8365U, 4 cores, 16 GB RAM):

| Measurement | Value |
|---|---|
| Program start until ready | About 23 s, mostly the intent model; it also contacts Hugging Face each start |
| Typed command to device acknowledgement | 47 to 94 ms |
| Voice, end of recording to acknowledgement | 1172 and 1218 ms |
| Device acknowledgement alone | Median 62 ms over 192 commands |
| Current voice, time to render a sentence | 150 to 400 ms |
| Firmware size | 27 % flash, 6 % RAM |

## 4. Feature inventory

### 4.1 Where it is and how well it is proven

| # | Feature | Source | API | Automated tests | Physical status |
|---|---|---|---|---|---|
| 1 | USB link, reconnect | `app/link.py`, `messages.cpp` | `/health`, `/state` | `test_messages.py` (49) | PASS for link and upload. Unplug and replug NOT TESTED |
| 2 | OLED faces (12), text, animation | `faces.cpp` | none directly | Simulator only, no drawing tests | PASS, 16-step sequence |
| 3 | RGB LED | `actuators.cpp`, `config.yaml` | none directly | `test_fusion.py` | PASS |
| 4 | Buzzer | `actuators.cpp` | none directly | `test_fusion.py` | PASS |
| 5 | Light sensor | `sensors.cpp`, `fusion.is_dark` | `/state` | `test_fusion.py` | PASS; threshold not calibrated |
| 6 | Sleep and wake | `main._check_light`, `_idle_loop` | `/state.asleep` | `test_api.py` | PASS |
| 7 | Temperature, humidity | `sensors.cpp`, `link.clean_reading` | `/state` | `test_messages.py` | **FAIL**: 0 and 0 marked valid; sensor to be replaced |
| 8 | Touch | `dost.ino`, `main._on_touch` | none | `test_api.py` | PASS; one message per quick tap not confirmed |
| 9 | Dost microphone | `audio.cpp` | `/listen` | `test_messages.py` | PASS; signal quality issues |
| 10 | Laptop microphone | `stt.record_laptop_mic` | `/listen` | `test_api.py` (stand-in) | NOT TESTED |
| 11 | Transcription (Whisper `base.en`) | `app/stt.py` | `/infer/audio` | `test_stt.py` (12, Whisper replaced) | PASS on two clips |
| 12 | Voice command, touch to answer | `main._on_audio`, `handle_audio` | `/listen` | `test_api.py` | Logged: "Hi, Dost" understood twice; a silent clip gave `nothing_heard` |
| 13 | Text-to-speech | `app/speak.py` | none | `test_speak.py` (7) | PASS, five answers heard |
| 14 | Intent recognition | `app/intent.py`, `intents.yaml` | `/infer/text` | `test_intent.py` (49) | PASS through typed commands |
| 15 | Decision engine | `app/fusion.py` | `/decision` | `test_fusion.py` (69) | PASS for greeting, maths, emotion, joke |
| 16 | Maths | `app/math_solver.py` | `/infer/text` | 70 tests in two files | PASS |
| 17 | Jokes (12) | `app/jokes.py`, `jokes.yaml` | `/infer/text` | `test_jokes.py` (35) | PASS |
| 18 | Weather (Islamabad) | `app/weather.py` | via `/infer/text`, `/decision` | `test_weather.py` (15) | NOT TESTED on the device |
| 19 | Spotify login and playback | `app/spotify.py` | 7 routes | `test_spotify.py` (59, Spotify replaced) | Logged: account connected, music resumed, music face sent. On-device animation during real playback not confirmed |
| 20 | Return to resting face | `main._check_settle`, `fusion.rest` | `/state` | `test_api.py` | PASS |
| 21 | History and readings | `app/db.py` | `/history`; readings have no route | Through `test_api.py` | Logged: 2159 readings stored |
| 22 | API | `api/server.py`, `api/client.py` | 14 routes | `test_api.py` (53) | Running with the real device |
| 23 | Streamlit dashboard (5 pages) | `dashboard/` | uses REST and SQLite | **None** | Used by the user; pages not formally checked |
| 24 | Windows .exe | `build/dost.spec` | n/a | None | Existing build predates Spotify and jokes |

### 4.2 Limits, and what V3 does with each

| # | Limitation found | In React | V3 change needed |
|---|---|---|---|
| 1 | No resync after reset; repeated-message bursts on opening the port | Connection status, reconnect notice | Yes: resync, burst guard |
| 2 | Faces switch instantly; no smug, curious or thinking face | Avatar and "what the screen shows" | Yes: new faces, music animation |
| 3, 4 | Can only be changed as a side effect of a command | Light and sound controls | Yes: direct route |
| 5 | One threshold for both sleep and wake; too high for dim evening light | Light meter with the threshold marked | Yes: calibration, two thresholds |
| 6 | No way to ask for sleep or wake | Sleep and wake buttons | Yes: direct route |
| 7 | 0/0 accepted; an old value replaces a failed one with no age | Reading with a validity label | Yes: validity model |
| 8 | Only "touched"; a held pad repeats every 3 s | Last touch indicator | Optional: gestures |
| 9 | Recording blocks the firmware for 3 s, so the screen freezes | Listening state and countdown | Keep the block; report the state |
| 10, 11, 12 | Interface cannot tell when Dost listens or thinks. Whisper sometimes invents words for a quiet clip | Transcript with "heard" text and confidence | Yes: activity events |
| 13 | No start or end event, cannot be stopped, no device choice | Speaking state, stop, voice settings | Yes: new engine layer |
| 14 | Each sentence stands alone | "Not understood" feedback | Optional: follow-ups |
| 15 | One fixed sentence per situation | Shows rule and reason | Yes: line variety |
| 16, 17 | None blocking | Conversation | No |
| 18 | City fixed in code | Weather in the scene | Small: make the place a setting |
| 19 | See section 5, items 5 to 8 | Player, search list, error states | Yes |
| 20 | 5 s timer is not tied to speech; the longest of three sample sentences already lasts 4.5 s | Follows state | Yes: end of speech decides |
| 21 | Readings not in the API; one commit per second; no clean-up | History and charts | Yes: routes, retention |
| 22 | Replies have no declared shape; no origin check | Typed client | Yes |
| 23 | Polls; Google font needs internet | Replaced after parity | Retired last |
| 24 | Will not start if rebuilt today (item 9) | n/a | Yes |

## 5. Bugs and technical debt

"Confirmed" means reproduced or seen live. "By reading" means found in the code only.

| # | Problem | Evidence | Severity |
|---|---|---|---|
| 1 | Failed DHT22 readings (0 and 0) are stored and used as valid | Confirmed: every row checked after the first was 0/0 (1873 rows) | High |
| 2 | Opening the port sometimes delivers one message thousands of times for about a second. The copies arise on the laptop side (USB or driver) | Confirmed with test scripts; not seen in two program starts | High: a repeated touch could start many recordings |
| 3 | After a reset or replug, nothing sends the current face again: `_on_boot` only writes a log line | By reading | High for V3 |
| 4 | **Any website open in a browser on this laptop can make Dost record or disconnect Spotify.** The API does not check where a request comes from, and `POST /listen` and `POST /spotify/disconnect` need no body. Some browsers may add their own protection | Confirmed against a stand-in core: both returned 200 for a foreign origin | High |
| 5 | `/state` keeps the first song's title after the track changes | Confirmed: text "Falling In Love" while "Crush" was playing | Medium |
| 6 | The "Premium needed" warnings can never appear, because Spotify no longer returns `product` | Confirmed: `product` is `null` for the connected account | Low |
| 7 | A 429 reply from Spotify is shown as a generic error, and polling goes on every 5 s | By reading | Medium |
| 8 | Commands wait while Spotify is opened (up to 20 s and more), because the command lock is held | By reading | Medium |
| 9 | A newly built .exe should fail at start: `jokes.yaml` is not bundled | By reading | High for release |
| 10 | Long non-Latin song titles exceed the firmware's 383-byte limit and are dropped | Measured: 60 characters gave 430 bytes | Medium |
| 11 | Dashboard commands are logged with source `api`, so they cannot be told from scripts | Confirmed | Low |
| 12 | A quiet room is not reliably detected as silence | Confirmed in two clips; a later clip was detected correctly | Medium |
| 13 | Dost can hear its own laptop voice if touched while speaking | By reading; also noted in `HANDOFF.md` | Medium |
| 14 | Readings grow without limit: roughly 100 bytes each, so about 8.6 MB a day if always on | Estimated from `sample.db` | Low |
| 15 | No firmware version is reported, so the laptop cannot know what a board supports | By reading | Medium |

## 6. Hardware status

The brief's baseline predates the latest tests. Newer evidence:

| Component | Brief said | Now |
|---|---|---|
| LED and buzzer | Pending | Physical PASS |
| Touch | Incomplete | Physical PASS, with the quick-tap note |
| Microphone | Incomplete | Physical PASS, with quality issues |
| End-to-end flow | Pending | Typed commands Physical PASS; voice commands Logged |
| Light | 770 to 870 | Works; 37 to 3047 in this session. Phone torch gave about 3700 |
| Abnormal reading count | Not reproduced | Reproduced later and partly explained (item 2 above) |
| DHT22 | Fails | Still fails; replacement planned |

`HARDWARE_VALIDATION_REPORT.md` does not yet contain the voice and Spotify session. Still NOT
TESTED: laptop microphone, weather on the device, unplug and replug, formal dashboard check.

## 7. Documentation

- `README.md` is mostly right. It says the firmware was never uploaded; it has been.
- `docs/HANDOFF.md` predates Saad's 29 commits of 16 December.
- `firmware/README.md` says 8 faces; there are 12.
- `docs/contracts.md` matches the code.

## 8. Risks for the migration

| Risk | Why it matters | Answer |
|---|---|---|
| Features lost with Streamlit | It has no tests and reads SQLite directly, so gaps are easy to miss | Parity checklist in the roadmap; Streamlit goes last |
| `test_only_the_planned_endpoints` fails on any new route | It fixes the exact list | Update test and contract together, on purpose |
| Firmware and laptop versions drift | Two repositories of truth: the flash and Git | Report the firmware version; unknown faces already fall back to neutral |
| Overwriting a teammate's work | V3 touches files Saad wrote (dashboard, voice, Spotify) | Agree ownership first |
| No licence for Dost | Every local voice engine studied has terms that matter once an .exe is shared | Decide before shipping a voice |
