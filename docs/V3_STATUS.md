# V3: what is actually built

State on 2026-12-17, branch `feat/v3`. Not pushed, not merged. This file describes the real
code. The other `V3_*.md` files are the plan it started from; where they differ, this one is right.

## State at a glance

| Part | State | Checked how |
|---|---|---|
| One state for both bodies, live events, timers, settings | Built | Automatic tests, simulated Dost |
| React interface "Window Seat" with the virtual Dost | Built | Automatic tests in Edge, screenshots |
| Dost's own voice (Kitten TTS, changed to a robot boy) | Built | Measured. **Nobody has judged the sound yet** |
| Firmware 3.0.0: headphones, 4 new faces, talking mouth | Built, compiles | Drawn on the computer. **Never on a board** |
| Own window | Built | Opened, used and closed with the simulated Dost |
| `.exe` (1.3 GB folder) | Built | Started, used and closed with the simulated Dost, real voice at volume 0 |
| Streamlit dashboard | Kept, still works | All five pages rendered against the new program |

The board on the desk still runs the firmware of `a4d935f`. The new program is made to
work with it (tested with a simulated old Dost): new faces are replaced by the nearest old one, and
the mouth doesn't move there.

![Music](images/v3-music.png)

More: [asleep](images/v3-asleep.png), [all faces](images/v3-faces.png),
[the same faces on the small screen, drawn by the firmware code](images/v3-oled.png).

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
| Python (`python -m pytest`) | 572 passed |
| Interface units (`npm test`) | 13 passed |
| Interface with the real program and the simulated Dost, in Edge (`npm run e2e`) | 18 passed |
| Firmware | Compiles: 28 % of flash, 6 % of memory |
| Firmware drawing on the computer (`firmware/preview`) | Looked at: all 16 faces. Found and fixed a headband that wrapped round the screen |
| **Physical Dost with V3** | **Not tested at all** |

The board was not on USB that night (unplugged at 22:35), so V3 has not even talked to the real
Dost with the old firmware. It only showed correctly that nobody was plugged in.

No test played a sound, used a microphone or talked to a real Spotify account. The Spotify tests
use a fake Spotify.

Cost: the page uses about 8 % of one core while he rests and 4 MB of script memory. The program
uses 2 % of one core and about 715 MB, nearly all of it the AI models.
The `.exe` shows its window after 2 to 3 s, is ready after about 15 s, and closes in 4 s. Once the
models are downloaded, starting needs no internet.

## Physical tests still to do

After uploading firmware 3.0.0 (this needs Hadi's go-ahead; the backup of the old flash is in
`D:\antigravity\Dost-backups`):

1. Start Dost. Device panel shows firmware 3.0.0 and no "older" notice.
2. Press every face in the Device panel. Both bodies show the same one within half a second.
3. Ask something. The mouth on the small screen moves as long as the voice, and stops with it.
4. Play a song on Spotify. Headphones come down, the head sways, notes rise. Pause: they go.
5. Touch the pad while he talks. He stops and listens.
6. Pull the cable and plug it in again. He reconnects with the right face.
7. Lamp off for 5 s, then on. He sleeps, then wakes. Evening light must not send him to sleep.
8. Leave him alone for 30 minutes. Do the glances and smug looks feel right, or too many?
9. With the old firmware (before uploading): steps 2 and 4 show the older faces.
10. The laptop's microphone, chosen in Settings.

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

The repo has no licence yet. `phonemizer` and `eSpeak NG`, which the new voice needs, are GPL 3.
Using them yourself is fine. Giving away an `.exe` that contains them most likely means that all
of Dost must be GPL 3 compatible. Two ways out: choose GPL 3, or give away a build without the
voice (leave out `models/kitten-nano-0.8`; he then uses the Windows voice). Kitten's model is
Apache 2.0.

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
