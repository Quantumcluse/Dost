# V3: what is actually built

State on 2026-12-18, branch `feat/v3-interface` (the interface redesign, on top of `feat/v3`).
Not pushed, not merged. This file describes the real
code. The other `V3_*.md` files are the plan it started from; where they differ, this one is right.

## State at a glance

| Part | State | Checked how |
|---|---|---|
| One state for both bodies, live events, timers, settings | Built | Automatic tests, simulated Dost |
| React interface: Dost in his world, the dock and panes (redesigned again 2026-12-18) | Built | Automatic tests in Edge, screenshots |
| Remembering about you, stickers, breaks, focus companion, games, dancing (2026-12-18) | Built | Automatic tests, simulated Dost, screenshots. **Dancing never heard real music** |
| Dost's own voice (Kitten TTS, changed to a robot boy) | Built | Measured. **Nobody has judged the sound yet** |
| Firmware 3.0.0: headphones, 4 new faces, talking mouth | Built, compiles | Drawn on the computer. **Never on a board** |
| Own window | Built | Opened, used and closed with the simulated Dost |
| `.exe` (1.3 GB folder) | Built | Started, used and closed with the simulated Dost, real voice at volume 0 |
| Streamlit dashboard | Kept, still works | All five pages rendered against the new program |
| Firmware 3.2.0 (protocol 4): records until you stop talking (up to 8 s), joke face, pad must be let go between touches (2026-12-19) | Built, flashed | On the board: quiet room stops after 4 s, the laptop speaking stops 0.85 s after the sentence. **Not yet tried with a person's voice** |
| Mood of the day: cheerful, proud, sleepy, calm, quiet (2026-12-19) | Built | Automatic tests. **Not yet lived with for a day** |
| His name misheard as "Those" is corrected at the start of a sentence (2026-12-19) | Built | Automatic tests |

The board on the desk still runs the firmware of `a4d935f`. The new program is made to
work with it (tested with a simulated old Dost): new faces are replaced by the nearest old one, and
the mouth doesn't move there.

![Dost at night, with a focus session running around him](images/v3-night.jpg)

More: [day](images/v3-home.jpg), [music](images/v3-music.jpg), [the room](images/v3-room.jpg),
[asleep in a dark room](images/v3-asleep.jpg), [the device](images/v3-device.jpg),
[all faces](images/v3-faces.jpg),
[the same faces on the small screen, drawn by the firmware code](images/v3-oled.png).
The screenshots show simulated states from the tests, not the real Dost; the song and its cover
are made up.

## Added on 2026-12-18

- **Remembering about you.** "My name is…", "my favourite song is…", "I love…", dates and
  birthdays, said or typed. Kept only in the local database; Memory, About you lists everything
  and forgets any of it. He greets you by name, wishes a happy birthday once, and plays "my
  favourite song".
- **Stickers above his head**: the song, a day coming up (a month ahead, a birthday a week), and
  rain or snow outside. The program looks at the weather every 10 minutes and says when rain,
  snow or a storm starts.
- **Breaks.** After 90 minutes at the laptop without a 5-minute break (from whether a key or the
  mouse was used, nothing more) he suggests a stretch, and does one, or water. Between 01:00 and
  05:00 with the light on, bed, once a night. Silent in quiet hours, never during focus.
- **Focus companion.** Sessions are kept; at the end he says today's and this week's minutes; the
  Focus pane shows the last 7 days. He wears glasses while you focus and nods off once in long
  sessions.
- **Games.** Reaction and rock, paper, scissors, with the touch pad (1, 2 or 3 taps), the Play pane
  or voice. During a game the pad plays instead of listening. No firmware change: the desk gets
  ordinary face, text and buzz messages, every line within its 21 characters.
- **Dancing to the beat.** While a song plays the program hears the laptop's own sound (Windows
  loopback, SoundCard, in memory only) and finds the tempo and phase; his sway then nods on each
  beat. Without a clear beat he keeps the old slow sway. Tested only on made-up click tracks; the
  loopback was checked to record on this laptop with nothing playing (it then reports no beat).

## The interface

Redesigned a second time on 2026-12-18. The first redesign (satellites on a ring and lenses)
read like a smart-home diagram, and the purple Dost looked like many other robots. This one puts
him in a small world of his own, under a layer of glass.

- **Dost** has a new body: a wide porcelain head with a dark glass visor for a face, ear fins
  with red edges that show his mood (up when curious or listening, down when sad or asleep, one
  up when confused), floating mitten hands, a small body with the real LED's colour in its core,
  and a red knitted scarf, which is how you know him without the logo. He hovers over a glossy
  floor and is reflected in it. All 16 faces of the desk Dost, the talking mouth, blinking,
  glances, the wave, the hop and the patting stay; the scarf tail and fins follow his movement
  with a little delay, and the fins twitch now and then. Headphones come down for music.
  `?gallery` shows every face; `?gallery&hero=sad` shows one large.
- **His world** is a horizon, not a room. The sun crosses the sky with the real hour and is the
  moon at night. The weather outside is in his sky (clouds, rain, snow, fog). When the light
  sensor says your room is dark, it's night in his world; a lit room in the evening is a lamp.
  While a song plays, a sticker above his head shows the cover, the song and the artist, like a
  music sticker in a story, and opens Music when pressed (on small windows it gives way to his
  words and to panes; the dock still shows the song). The song's colours mix into the sky of
  that hour (only if the cover can be read; nothing is made up). While he listens, rings spread over the floor. A timer or focus session is
  a ring of light around his feet that runs out; in a focus session the clouds go and the light
  dims a little. Two tones follow: light (day) and deep (dusk, night, dark room).
- **The dock** at his feet: Music, Room, Memory and Focus, each a labelled button that shows how
  it is now (the cover and song, the temperature or "check sensor", the countdown with a stop
  button), with the talk line in the middle. Typing anywhere goes to the talk line. Device,
  Settings and Help are labelled buttons at the top right.
- **Panes**: what you open appears as a glass pane beside him, as high as its content. He steps
  aside and looks at it; it never covers him or the dock (tested at four sizes). Esc and Back
  close it, and focus goes back to the button that opened it. Room and Music open on his left,
  the rest on his right. Each pane starts with a sentence from Dost about real readings, in his
  own type, before the numbers.
- **Glass** in three weights: regular for panes, the dock and the top buttons, clear for the talk
  line and his words, and plain fills inside a pane. In Edge and the window, the rim of the glass
  bends what is behind it like a thick lens, and the pointer is a light that the rims catch; far
  things (sun, clouds, stars) shift a little against it. "Less transparency" in Settings,
  or the Windows setting, makes everything solid.
- **Type**: one typeface everywhere, also for what Dost says: Apple's San Francisco where the
  system has it (a Mac), otherwise Inter, the open font closest to it (SF Pro may not be shipped
  with an app). Light weights: regular for reading, medium for labels, semibold only for titles.
- While a song plays, its name is only on the sticker; the speech bubble shows what he says.
- Small windows (under 860 px): Dost on top, the talk line and the dock below him, panes as
  sheets from the bottom.

Where it is in the code: `web/src/avatar` (his drawing and the springs that move it),
`web/src/scene/World.tsx` and `styles/world.css` (his world), `web/src/ui/Dock.tsx`,
`ui/Pane.tsx`, `ui/liquid.ts` (the bending glass and the pointer light), `styles/tokens.css`
(colours, glass and type). The backend, its routes and the firmware were not changed.

## How it works now

```text
        claims (who wants to show what)
touch, voice, typing, music, light, timer, idle
                  |
          app/companion.py        the highest layer wins
                  |
      +-----------+-----------+
  app/link.py             app/events.py
  USB, the desk Dost      /events, the virtual Dost
```

- `app/core.py` joins everything. `app/main.py` only starts it.
- **Layers**, lowest first: rest, idle moment, sleep, music, waking, joke, by hand, answer,
  thinking, listening. When one ends, the one below shows again. This replaced timers that
  overwrote each other.
- `/events` sends the **whole** state at every change. The blueprint planned small patches with
  sequence numbers; whole states are about 2 kB and can't get out of step.
- After a replug or a restart of the board, the current face is sent again.
- `web/src/live/api.ts` is generated from the program's API. `tests/test_openapi.py` fails when
  they differ.
- The virtual Dost is one SVG. A face is a set of numbers (`web/src/avatar/poses.ts`), moved by
  springs (`rig.ts`). The face is always the one on the desk.
- Only Dost's own page may change anything or listen to `/events`. Other websites get 403.

## Decisions that differ from the plan

| Plan | Now | Why |
|---|---|---|
| Kokoro voice | Kitten TTS nano 0.8, voice "Leo" | Kokoro needs 2.0 s per sentence on this laptop, Kitten 0.4 to 0.5 s |
| Motion library | Own springs, 150 lines | Every value is a spring anyway; a smaller page |
| Chart library | Own SVG chart | Three simple lines, with real gaps |
| Happy face while resting | Calm face, light off | Happy now means something. Can be changed in Settings |
| Dark below 800 | Asleep below 450, awake above 650 | Measured in the room: lamp off 37 to 214, lamp on 800 to 950 |
| Touch gestures (long, double) | Not built | Can't be tuned without the board |

New and not in the plan: timers and focus sessions, welcome back after a break, quiet hours,
patting his head, the journal in his own words.

## Voice

Measured on this laptop with ten typical sentences; "understood" is how Whisper `base.en` hears
the finished Dost voice.

| Voice | Time per sentence (median) | Wrong words of 59 | Pitch as Dost |
|---|---|---|---|
| **Kitten nano, Leo** | 0.44 to 0.54 s alone, 0.94 s in the busy first run | 2 | 250 Hz |
| Kitten mini, Leo | 1.97 s | 2 | 257 Hz |
| Kokoro fp32, Puck | 2.05 s | 1 | 147 Hz |
| Piper, Kristin | 0.20 s | 2 | 178 Hz |
| Windows, Zira | not measured | 2 | 230 Hz |

Sentences he says often are kept in `data/voice_cache` (13 ms). The first sentence after a start
takes about 4 s if it isn't there yet. Samples to listen to: `D:\antigravity\Dost-voice-lab\dost`.

## Tests

| Kind | Result |
|---|---|
| Python (`python -m pytest`) | 679 passed |
| Interface units (`npm test`) | 14 passed |
| Interface with the real program and the simulated Dost, in Edge (`npm run e2e`) | 30 passed, including nothing cut off or overlapping at six window sizes (1920 x 1080 to 420 x 800) and no pane over Dost or the dock |
| Firmware | Compiles: 28 % of flash, 6 % of memory |
| Firmware drawing on the computer (`firmware/preview`) | Looked at: all 16 faces. Found and fixed a headband that wrapped round the screen |
| **Physical Dost with V3** | **Not tested at all** |

The board was not on USB that night (unplugged at 22:35), so V3 has not even talked to the real
Dost with the old firmware. It only showed correctly that nobody was plugged in.

No test played a sound, used a microphone or talked to a real Spotify account. The Spotify tests
use a fake Spotify.

Cost (2026-12-18, after the new features): about 8.5 % of one core while he rests at 1280 x 800.
One beat estimate takes about 7 ms, every 2 s while a song plays. Earlier measurement: the page used about 10 to 12 % of one core while he rests, by day and by night and with a
pane open, and about 3.5 MB of script memory (the previous interface: about 9 %). Measured
in Edge at 1280 x 800 with the simulated Dost; not measured while a song plays. The program
uses 2 % of one core and about 715 MB, nearly all of it the AI models.
The `.exe` shows its window after 2 to 3 s, is ready after about 15 s, and closes in 4 s. Once the
models are downloaded, starting needs no internet.

## Physical tests still to do

After uploading firmware 3.0.0 (this needs Hadi's go-ahead; the backup of the old flash is in
`D:\antigravity\Dost-backups`):

1. Start Dost. Device (top right) shows firmware 3.0.0 and no "older" notice.
2. Press every face under Device. Both bodies show the same one within half a second.
3. Ask something. The mouth on the small screen moves as long as the voice, and stops with it.
4. Play a song on Spotify. Headphones come down, the head sways, notes rise. Pause: they go.
5. Touch the pad while he talks. He stops and listens.
6. Pull the cable and plug it in again. He reconnects with the right face.
7. Lamp off for 5 s, then on. He sleeps, then wakes. Evening light must not send him to sleep.
8. Leave him alone for 30 minutes. Do the glances and smug looks feel right, or too many?
9. With the old firmware (before uploading): steps 2 and 4 show the older faces.
10. The laptop's microphone, chosen in Settings.
11. Play rock, paper, scissors with the pad: 1, 2 and 3 taps give rock, paper and scissors.
12. The reaction game: "NOW!" and the buzz come together, and a pad tap stops the clock.
13. Play a song with a clear beat: in the window he nods on the beat. Try a quiet song too.

## Known problems

- The DHT22 is broken (it sends 0 and 0). It is shown as "Check sensor" and never as 0 °C. Needs a
  new sensor, or a check of its wires.
- The mouth follows the loudness of the voice, not the letters. On the small screen it only moves
  in a fixed rhythm.
- The sway to music is always the same speed. Spotify gives new apps no sound and no tempo.
- Old sensor readings are never deleted: about 86,000 rows a day.
- Closing the window ends Dost. There is no icon in the taskbar corner yet.
- Entering a place for the weather needs its coordinates.

## Licence

Dost's own code is MIT (see `LICENSE`). `phonemizer` and `eSpeak NG`, which the new voice needs,
are GPL 3. Using them yourself is fine, and MIT code may be combined with them. But an `.exe` that
contains them is most likely a combined work that must be given away under GPL 3 terms. To avoid
that, give away a build without the voice (leave out `models/kitten-nano-0.8`; he then uses the
Windows voice). Kitten's model is Apache 2.0.

## For Saad and Maryum

- `docs/contracts.md` got additions: protocol 2, the new routes, a `timers` table, the `timer`
  command. Nothing old was removed or changed. They need your agreement before a merge.
- `firmware/dost/faces.cpp` has a new music face in place of the rolling eyes and bars.
- Streamlit stays until you both agree that the new interface can replace it.

## Next

1. Hadi listens to the voice and tries the interface with the real Dost. The old firmware should
   work; that is not checked yet.
2. Upload firmware 3.0.0 and do the physical tests.
3. Agree on the contract and the licence, then open the pull request.
4. Then: icon in the taskbar corner and start with Windows, thin out old readings, place search.
