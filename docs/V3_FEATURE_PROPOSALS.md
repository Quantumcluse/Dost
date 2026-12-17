# Dost V3: feature proposals

Status: proposal, waiting for approval. These are additions beyond the features already requested
in the brief. All run locally and free of charge. None needs new hardware unless stated.

**Complexity:** S = one small module or screen part. M = several parts of one layer. L = laptop,
firmware and interface together.

## 1. Overview

| # | Feature | Group | Complexity | Priority |
|---|---|---|---|---|
| 1 | Honest body: Dost explains his own faults | **Essential** | S | 1 |
| 2 | Light calibration | **Essential** | S | 1 |
| 3 | Line variety | **Essential** | S | 1 |
| 4 | Touch to interrupt | **Essential** | S | 1 |
| 5 | Welcome back | Optional | S | 2 |
| 6 | Timers and focus sessions | Optional | M | 2 |
| 7 | Spoken reminders | Optional | M | 2 |
| 8 | Touch gestures | Optional | M | 2 |
| 9 | Short follow-ups | Optional | M | 2 |
| 10 | Dost's journal | Optional | M | 2 |
| 11 | Mood of the day | Optional | M | 3 |
| 12 | Song guessing game | Optional | M | 3 |
| 13 | Room comfort advice | Optional | S | 3, after the new sensor |
| 14 | Local small talk | Experiment | L | 4 |

Recommended for V3: 1 to 4, plus 5, 6 and 8. They show most on the real device for the least
work.

## 2. Essential for V3

### 1. Honest body

- **What:** Dost knows when a part of him is not working and says so in character: "My
  thermometer is broken, so I can't tell you the temperature."
- **How:** the sensor validity states and problem events from the blueprint choose the line, the
  `confused` face and a fix-it hint in the interface.
- **Technology:** companion state, `fusion.py`. **Hardware:** existing.
- **Performance:** none worth measuring.
- **Why:** today "how is the room" reports 0 degrees. Admitting a fault is more useful and more
  charming.
- **Feasibility:** high. The DHT22 failure is a ready test case.

### 2. Light calibration

- **What:** a 30-second guided setup: "Make the room as bright as usual... now as dark as when
  you sleep."
- **How:** takes the median reading of each step and sets separate sleep and wake thresholds
  between them. It refuses when the two are too close.
- **Technology:** settings route, one React panel. **Hardware:** existing light sensor.
- **Performance:** none.
- **Why:** with the present value dim evening light counts as "dark", so Dost sleeps whenever he
  is idle. The smug look and idle life would rarely be seen without it.
- **Feasibility:** high. Dim room light, torch and covered sensor gave clearly different values.

### 3. Line variety

- **What:** three to five ways of saying each fixed line, never the same one twice in a row.
- **How:** a lines file with a delivery style for each entry. `fusion.py` chooses the situation;
  a small picker chooses the wording.
- **Technology:** YAML and the voice phrase cache. **Hardware:** none.
- **Performance:** a slightly larger cache; these lines still play immediately.
- **Why:** repetition is what makes a companion feel like a machine.
- **Feasibility:** high. Tests that compare exact sentences need updating.

### 4. Touch to interrupt

- **What:** touching Dost while he talks stops him and starts listening.
- **How:** the new player can stop; the touch handler stops speech before recording.
- **Technology:** `sounddevice`. **Hardware:** existing touch pad.
- **Performance:** none.
- **Why:** it feels natural, and it keeps his own voice out of the recording.
- **Feasibility:** high, once the new player exists.

## 3. Optional

### 5. Welcome back

- **What:** Dost greets you when you return after a long break, and stays quiet otherwise.
- **How:** Windows reports the time since the last key or mouse movement. After 30 minutes
  away, the first movement triggers one greeting. Only that duration is used, never what was
  typed. Quiet hours apply, and it can be switched off.
- **Technology:** `GetLastInputInfo` through `ctypes`. **Hardware:** none.
- **Performance:** one tiny call a second.
- **Why:** the strongest "he noticed me" moment for very little work.
- **Feasibility:** high.

### 6. Timers and focus sessions

- **What:** "Set a timer for ten minutes", or a 25-minute focus session. Dost concentrates with
  you and celebrates at the end.
- **How:** new `timer` intent, a scheduler in Python, a progress line on the OLED, a scene object
  in React. During focus, idle jokes and smug looks stop.
- **Technology:** standard library, the existing number-word parser. **Hardware:** OLED, buzzer,
  LED.
- **Performance:** none. The OLED is updated once a second at most.
- **Why:** gives the desk buddy a daily purpose.
- **Feasibility:** high. Timers must survive a restart, so they are stored in SQLite.

### 7. Spoken reminders

- **What:** "Remind me to call Ali at five."
- **How:** new `reminder` intent, time parsing, one new table. Dost repeats the time aloud before
  saving.
- **Technology:** SQLite, own small parser or a library such as `dateparser`. **Hardware:**
  buzzer, LED, laptop speaker.
- **Performance:** small.
- **Why:** practical, private and offline.
- **Feasibility:** medium. Names and times are where `base.en` makes mistakes, so confirmation
  is required. Reminders work only while the laptop is awake, and the interface says so.

### 8. Touch gestures

- **What:** tap to talk, double tap to pause or resume music, hold to pet him: closed happy eyes
  and a small giggle.
- **How:** the firmware reports press and release; the laptop recognises the gesture.
- **Technology:** one added field in the `touch` message. **Hardware:** existing pad.
- **Performance:** a single tap waits about 300 ms to rule out a double tap. It can be turned
  off if that feels slow.
- **Why:** petting is the most "alive" interaction this hardware allows.
- **Feasibility:** medium. The 3 s lock must be redesigned and the pad tested with several people.

### 9. Short follow-ups

- **What:** "What's the weather?" and then "And tomorrow?" "12 times 7", then "plus 10".
- **How:** remembers the last command and result for 60 s. Only weather and maths at first.
- **Technology:** rules in `fusion.py`; the forecast needs one more Open-Meteo field.
  **Hardware:** none.
- **Performance:** none.
- **Why:** turns single commands into a conversation.
- **Feasibility:** medium. A wrong guess is worse than asking again, so unclear cases ask.

### 10. Dost's journal

- **What:** a short daily page in his voice: "You asked me nine things. Seven were songs. I was
  asleep most of the afternoon."
- **How:** templates filled from real database counts. Nothing is invented, and an empty day says
  so.
- **Technology:** SQLite queries, React. **Hardware:** none.
- **Performance:** one query a day.
- **Why:** turns analytics into something you would read.
- **Feasibility:** high.

### 11. Mood of the day

- **What:** a slow mood that shifts with the day: cheerful after jokes, sleepy late at night,
  proud after many right answers.
- **How:** one number from -1 to 1 that drifts back to zero. It changes how often idle moments
  happen and which line variant is chosen. It never changes an answer.
- **Technology:** `idle.py`. **Hardware:** none.
- **Performance:** none.
- **Why:** makes two days feel different.
- **Feasibility:** medium. It needs careful tuning and must never become unpleasant.

### 12. Song guessing game

- **What:** Dost starts a song from a playlist you choose and you name it aloud.
- **How:** Spotify plays; the title stays hidden on both screens; the heard text is compared
  loosely with the title.
- **Technology:** Spotify, Whisper, `difflib`. **Hardware:** microphone, OLED, LED.
- **Performance:** the same as a voice command.
- **Why:** an excellent live demonstration.
- **Feasibility:** medium. Music playing from the laptop disturbs recording, so it must pause
  before listening. Reading playlists needs an extra Spotify permission and a check of the
  current rules.

### 13. Room comfort advice

- **What:** one gentle remark when the room has been too hot, humid or dark for a while.
- **How:** a rule with a time condition and at most one remark every two hours.
- **Technology:** `fusion.py`. **Hardware:** **a working DHT22**.
- **Performance:** none.
- **Why:** gives the sensors a purpose.
- **Feasibility:** high after the sensor is replaced and retested.

### 14. Local small talk (experiment)

- **What:** Dost answers questions outside his fixed commands with a small language model on the
  laptop.
- **How:** used only when no command is recognised, with a short character description and strict
  length limit. Facts about the room come only from Dost's own data.
- **Technology:** a small open model through `llama.cpp` or similar; to be studied separately.
  **Hardware:** existing laptop.
- **Performance:** **heavy.** Expect one to several more gigabytes of memory, and slow answers on
  this 4-core processor. Nothing has been measured.
- **Why:** the largest step towards real conversation.
- **Feasibility:** uncertain. Off by default, separate download, and not part of the V3 promise.

## 4. Considered and not recommended

| Idea | Reason |
|---|---|
| Wake word ("Hey Dost") | Recording blocks the firmware, and a constantly listening microphone changes the privacy promise |
| Dancing to the beat | Spotify gives new apps no tempo or audio analysis |
| Recognising your face or mood by camera | Privacy cost is out of proportion to the benefit |
| Moving head or arms | There is no servo; it would need new parts and a separate power supply |
| Speaking through Dost himself | No speaker or amplifier is fitted; possible as a later hardware project |
