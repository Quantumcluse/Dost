# Dost V3: implementation roadmap

Status: proposal, waiting for approval. Nothing starts before that.

**Complexity:** S, M, L and XL compare milestones with each other. They are not time estimates:
hardware checks and approvals depend on people being available.

## 1. Order and dependencies

```text
M0 Agree and prepare
 └─ M1 Reliable base
     └─ M2 One state, live events
         ├─ M3 React shell and living avatar ──┐
         ├─ M4 New firmware faces and idle ────┼─ M6 All screens, parity
         └─ M5 Voice ──────────────────────────┘      └─ M7 Desktop window and .exe
            (the listening test can start after M0)         └─ M8 Retire Streamlit, release
```

| Milestone | Complexity | You can see |
|---|---|---|
| M0 Agree and prepare | S | Decisions recorded |
| M1 Reliable base | M | Dost stays awake in a lit room, honest sensors |
| M2 One state, live events | L | Device recovers after a replug |
| M3 React shell and avatar | XL | Virtual Dost mirrors the real one |
| M4 Firmware faces and idle | L | Headphones, smug look |
| M5 Voice | L | The new voice |
| M6 All screens | XL | Everything Streamlit does, in React |
| M7 Desktop and .exe | M | Dost starts like a normal program |
| M8 Retire and release | S | V3 |

M2 comes before any visible work on purpose. Without one state, the avatar would be built twice.

## 2. Rules for every milestone

- One feature branch, for example `feat/v3-companion-state`. Nothing is developed on `main`.
- No push, merge, firmware upload or new dependency without Hadi's approval.
- All tests pass before each commit. The 418 present tests are only changed together with a
  deliberate change of behaviour, and the commit says why.
- Commits use the configured human Git identity, with no AI attribution lines.
- One logical change per commit. The lists below are boundaries, not a quota.
- Test levels are reported separately: **automated**, **fake Dost**, **physical**. Only a person
  watching the real device can give a physical pass.

## 3. Milestones

### M0: Agree and prepare (S)

**Work:** answer the decisions in section 5; agree file ownership and the contract change with the
team; approve dependencies; replace the DHT22 when the part arrives.

**Accept when:** decisions are written down, and it is clear who may edit which file.

**Tests:** none. **Commits:** `docs: add V3 discovery and blueprint`,
`docs: record hardware validation results`

### M1: Reliable base (M). Needs M0

**Work:**

1. Bundle `jokes.yaml` in the .exe.
2. Sensor validity: 0/0 is invalid, readings have an age, invalid values are stored as empty.
3. Guard against repeated messages after opening the port.
4. Accept changes only from Dost's own page (origin check).
5. Limit serial lines to 383 bytes; send UTF-8; refresh the title when the song changes.
6. Two light thresholds and the calibration function.
7. Spotify calls outside the command lock; respect `Retry-After` and quota errors.

**Accept when:**

- "How is the room" with the faulty DHT22 says the sensor is not working.
- A replayed burst of 12,000 copies stores a few rows and starts no more than one recording.
- A foreign-origin `POST /listen` is refused; Streamlit and the Spotify login still work.
- In the room's usual evening light Dost stays awake; covered, he falls asleep (physical).

**Tests:** new cases in `test_messages.py`, `test_api.py`, `test_spotify.py`; a recorded burst as
a test file.

**Commits:** one per numbered item, for example `fix(link): ignore repeated lines after opening the port`

**Done:** automated and physical checks passed, contract updated.

### M2: One state, live events (L). Needs M1

**Work:** `companion.py` with claims and priorities; move Core to claims one at a time; event bus;
`GET /events`; resync after `boot` and reconnect; listening, thinking and speaking states; declared
reply models; `source` on typed commands.

**Accept when:**

- Every layer pair in the priority table has a test.
- Present behaviour is the same, apart from approved changes.
- After unplugging and replugging, the OLED shows the right face within 3 s (physical).
- A stopped or slow browser never delays a command.
- Closing the program with a page open ends within 5 s.

**Tests:** arbiter with a fake clock; random claim sequences; event order, gaps, reconnecting and
queue overflow; contract snapshot of OpenAPI.

**Commits:** `feat(state): add companion state and priority rules`,
`refactor(app): drive faces through claims`, `feat(api): stream live events`,
`feat(link): resend the current face after a reset`

**Done:** no timer check outside the arbiter decides a face.

### M3: React shell and living avatar (XL). Needs M2 and the chosen visual direction

**Work:** first a **still drawing** of Dost and the Home scene for approval. Then `web/` with Vite
and generated types, design tokens, bundled fonts, live store, avatar rig, 15 states, local blink
and breathing, scene, offline and loose-plug views.

**Accept when:**

- Hadi has approved the still drawing before any animation is written.
- Every state change on the fake Dost appears on the avatar within 150 ms on this laptop.
- All 15 states and their transitions have no jumps, checked on a review page.
- Smooth at 60 frames a second; under 10 % of one core at rest; reduced motion respected.
- Lighthouse accessibility at least 95; everything reachable by keyboard.

**Tests:** pose and mapping tests; store tests with lost events; component tests; Playwright
against the fake Dost.

**Commits:** `feat(web): scaffold React app and API types`, `feat(web): add live state store`,
`feat(web): add avatar rig and poses`, `feat(web): add home scene`

**Done:** the avatar mirrors the real device side by side in front of a person.

### M4: Firmware faces and idle personality (L). Needs M2

**Work:** version in `boot`; `smug`, `curious`, `thinking`; `talk`; the headphones animation with
start and stop; blink-hidden changes; breathing; `ok:false` for 0/0; the idle director in Python.

**Accept when (physical):**

- Music starts, sways, shows notes and stops cleanly on pause, with no flicker.
- Smug appears at the agreed rate, lasts 2 to 3 s, and is cut short at once by touch, speech or
  music.
- All 12 present faces still look right, and touch reacts as before.
- 100 commands during the music animation are all acknowledged; median under 100 ms.
- 30 minutes of music without a reset.

**Tests:** idle director with a fake clock; the firmware must compile; both protocol versions
against the fake Dost.

**Commits:** `feat(firmware): report firmware version`, `feat(firmware): draw headphones while music plays`,
`feat(firmware): add smug, curious and thinking faces`, `feat(app): add idle moments`

**Upload:** only after approval, without erasing the flash. The backup is
`D:\antigravity\Dost-backups\esp32_flash_before_a4d935f_2026-12-17.bin`.

### M5: Voice (L). The listening test needs only M0; the rest needs M2

**Work:** install the approved engines in a **separate** environment; measure and compare; Hadi and
Saad choose; engine layer with fallback; effects; phrase cache; delivery styles; chirps; new player
with stop and loudness.

**Accept when:**

- The chosen engine meets the limits in blueprint section 8.2, with measurements written down.
- Cached lines start within 150 ms and new ones within 700 ms.
- Removing the engine, or the speaker, gives a clear message and no crash.
- Touch stops speech within 200 ms (physical).
- The licence decision is recorded before any .exe is shared.

**Tests:** fallback order, cache keys, style selection, stopping; no real audio in automated tests.

**Commits:** `docs: record voice comparison`, `refactor(voice): add engine interface and player`,
`feat(voice): add the new Dost voice`, `feat(voice): cache fixed phrases`

### M6: All screens and parity (XL). Needs M3; finishes after M4 and M5

**Work:** Conversation, Room, Music, Device, Journal, Settings, the routes they need, CSV export,
guide text.

**Accept when:** every line of the parity checklist passes, and each Spotify, sensor, microphone
and speaker failure shows a plain explanation.

**Parity checklist**

| Streamlit today | React screen |
|---|---|
| Live screen mirror, status tiles | Home |
| "Check sensor" for bad values | Room and Home |
| Last heard, recent activity | Home, Conversation |
| Typed command, example buttons | Conversation |
| Listen with Dost's or the laptop's microphone | Conversation, Home |
| Play a named song; play, pause, next; artwork | Music |
| Spotify Client ID, connect, disconnect | Settings |
| Key figures, command types, faces shown, response time | Journal |
| Temperature, humidity and light charts | Room |
| CSV of commands and readings | Journal |
| Guide page | Help panel |
| Settings shown | Settings, now editable |
| Opening another database (`--db`) | Start option of the program |

**Tests:** route contracts; component tests for empty, loading, error and stale data; Playwright
for each screen; the chart must show gaps for invalid data.

**Commits:** one per screen together with its routes, for example
`feat(room): show sensor history with gaps`

**Done:** Hadi and Saad use only React for several days without needing Streamlit.

### M7: Desktop window and .exe (M). Needs M6

**Work:** `pywebview` window; console loop moved off the main thread; single running copy; tray
option; frontend and voice files in the PyInstaller build; start without contacting Hugging Face
when models are present.

**Accept when:** it runs on a laptop without Python; the window appears within 3 s showing a waking
Dost; everything is ready within 25 s; a second start opens the existing window; the network can be
off.

**Tests:** a scripted start check of the built program; a manual check on a second laptop.

**Commits:** `feat(desktop): open Dost in its own window`, `build: package the V3 interface`

### M8: Retire Streamlit and release (S). Needs M7

**Work:** remove `dashboard/` and its packages in one commit of their own; update README, HANDOFF,
wiring guide and contract; full regression.

**Accept when:** the complete test plan passes, and Hadi and Saad both approve the removal.

**Commits:** `refactor: remove the Streamlit dashboard`, `docs: update guides for V3`

## 4. Test plan

| Area | Method | From |
|---|---|---|
| Python regression | Present `pytest` suite | Always |
| API contract | Reply models and OpenAPI snapshot | M2 |
| Live events | Order, gaps, overflow, shutdown (SSE in place of the WebSocket tests in the brief) | M2 |
| Avatar state machine | Every state and pair; no impossible values | M3 |
| Animation | Fixed-clock snapshots; frame-rate trace | M3 |
| React components | Vitest, Testing Library | M3 |
| Frontend with backend | Playwright with the fake Dost | M3 |
| Serial protocol | Both versions, broken lines, bursts | M1, M4 |
| Physical device | Written steps, confirmed by a person | M1, M2, M4, M5 |
| Performance | Memory, processor, latency at each milestone | M2 on |
| Packaging | Start on a clean laptop | M7 |

**Failure drills:**

| Failure | Expected result |
|---|---|
| USB pulled out, also during recording | Loose plug within 3 s; recovers by itself |
| Python program stopped | Avatar offline after 3 s; OLED offline after 10 s |
| Invalid sensor data | "Sensor problem", a gap in the chart |
| Spotify login expired, no Premium, quota used | A specific message; the rest keeps working |
| No microphone or speaker | Explained; typing still works |
| No internet | Only weather and Spotify are affected |
| ESP32 reset | Right face back within 3 s |
| Program restarted | React recovers without reloading |

## 5. Decisions needed first

| # | Decision | Recommendation |
|---|---|---|
| 1 | Visual direction | A, Window Seat |
| 2 | Blueprint as a whole, including SSE instead of WebSockets | Approve |
| 3 | Resting face: neutral, or today's smile with green light | Neutral, light off |
| 4 | Contract change, and who edits Saad's and the firmware files | Agree with Saad, and with Maryum if still on the team |
| 5 | Voice: allow test installs in a separate environment | Yes: Kokoro, Kitten 0.8, Piper |
| 6 | Dost's own licence, needed before sharing an .exe | Decide by M5; GPL 3 looks compatible with all three test candidates, but check each licence |
| 7 | Desktop: `pywebview` in M7 | Approve, confirm at M6 |
| 8 | Optional features for V3 | Numbers 5, 6 and 8 |
| 9 | Deleting detailed readings after 30 days | Yes, but off until confirmed |
| 10 | Committing the V3 documents and hardware report | On a `docs/` branch |
| 11 | Old local branch with an AI co-author line (`8145e48`) | Leave untouched, never merge |

## 6. First step after approval

M1, item by item, beginning with the sensor validity fix and the origin check. Both are small,
useful without the rest of V3, and need no new dependency.
