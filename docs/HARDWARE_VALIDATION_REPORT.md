# Hardware validation report

**In progress.** PASS = physically tested and working. FAIL = tested and not working.
NOT TESTED = not yet physically verified.

## Setup

| Item | Value |
|---|---|
| Date | 17 December 2026 |
| Branch and commit | `main`, `a4d935f` |
| Board | ESP32-D0WD-V3 (revision 3.1), dual core, 4 MB flash |
| USB chip and port | Silicon Labs CP2102 on COM3, driver 11.6.0.420 (installed during this session) |
| Firmware | Unmodified `a4d935f`, built for `esp32:esp32:esp32` with core 3.0.0 |
| Upload | Succeeded; all sections verified; no full flash erase |
| Previous firmware | An unidentified Dost build that already had the new faces; full 4 MB backup kept outside the repository |

## Results

| Component | Status | Evidence |
|---|---|---|
| USB connection and upload | PASS | Port found, upload verified |
| Boot | PASS | 3 of 3 resets: one boot message after about 0.6 s, then readings; no reset loop |
| Serial messages | PASS | 192 of 192 commands acknowledged in 16 minutes; 50 to 120 ms, median 62 ms |
| Display: 12 faces, animations, text, long text | PASS | 16-step sequence watched and confirmed correct by the user |
| DHT22 temperature and humidity | FAIL | First reading after a reset is `null`, then always `temp 0, hum 0, ok true`. Cause not yet known. User will replace the sensor later; retest then |
| Light sensor | PASS | Typical values: covered about 600, uncovered about 1850, phone torch about 3700. Threshold not calibrated |
| Touch pad | PASS | No false touches in 10 s untouched; touches detected; holding repeats every 3 s as designed; stops on release. Three prompted taps gave messages at 1.5, 4.5 and 10.1 s, so one message per quick tap is not yet confirmed |
| RGB LED | PASS | Red, green, blue, white, orange and off confirmed by the user; no swapped colours |
| Buzzer | PASS | One, two and three beeps confirmed by the user |
| INMP441 microphone | PASS | Complete 3 s clips (96000 bytes) arrive. Whisper transcribed two spoken clips as "1, 2, 3, hello, 1, 2, 3" and "I'm saying it again, can you hear me? Can you hear me?"; wording confirmed by the user. Sound quality issues: see issue 4 |
| Laptop microphone and transcription | NOT TESTED | |
| Laptop speech (Dost has no speaker) | PASS | All five spoken answers heard by the user |
| Sleep and wake with light | PASS | Slept in the dark; woke with "I AM AWAKE!" when the user turned the light on (reading 3379) |
| Return to resting face | PASS | About 5 s after each answer; confirmed on the screen by the user |
| Jokes | PASS | Question, then `what?`, then laughing face with the answer |
| Music commands (Spotify) | NOT TESTED | Only the music face was checked |
| Unplug and replug | NOT TESTED | |
| Application, typed commands | PASS | `hello dost`, `what is 12 times 7`, `be angry`, `tell me a joke`, `what?`: correct on screen and aloud; 47 to 94 ms to Dost's reply |
| Application, voice commands | NOT TESTED | |
| Dashboard with the real device | NOT TESTED | |

## Issues

1. **Failed DHT22 readings are accepted as valid.** The firmware marks 0 °C and 0 % as
   `ok: true`, so the laptop program would use them. The fault was there before and after
   the upload.
2. **Repeated messages just after the port opens (intermittent).** After the port had been
   closed for 20 s or more, opening it sometimes delivered the same reading thousands of
   times for about a second, then normal readings. One capture held 12376 readings but only
   4 different ones: 606 KB in about a second, several times what the serial link can carry,
   so the copies are made on the laptop side (USB or driver), not sent by Dost's firmware.
   Seen in 6 openings after a gap of 20 s or more, though not every time, and in none after
   about 8 s. It probably also explains the 4706 readings in the first display run. The exact
   cause is not known. Risk, not yet tested: the laptop program would save the copies as
   real readings at start-up, and a repeated touch message could start many recordings.
3. **`room.dark_light` (1700) needs calibrating.** In the dimly lit room the sensor gave
   about 770 to 870 in earlier runs, and 790 to 910 with the torch confirmed off. Dost would
   treat that as dark. During the light test
   the starting value was about 2900, and 1850 after uncovering; a phone light was on
   nearby, so neither is a clean value for normal room light.
4. **Dost's microphone signal has strong low-frequency rumble, and a quiet room is not
   detected as silent.** In the spoken clips nearly all the energy was below 80 Hz and one
   clip was partly overloaded; the program filters this range out, and the speech was still
   transcribed. In a clip where nobody spoke, Whisper invented a sentence instead of Dost
   reporting that it heard nothing. Possible settings to review: `stt.silence_rms` and
   `AUDIO_SHIFT`. Nothing has been changed.

## Next steps

Test voice commands, the dashboard, and unplug and replug. Issue 2 did not occur in the first
application run, so its effect there is still unknown. Retest the DHT22 after it is replaced;
until then, room, weather and hot-room results are not valid.
