# Dost firmware

Arduino code for the ESP32 WROOM-32 (30-pin). Board: **ESP32 Dev Module**
(`esp32:esp32:esp32`), core **esp32 by Espressif 3.x** (tested with 3.0.0; 4.x is
not the version in the plan, so pin it).

This hardware has **no servo**: the firmware accepts the `"servo"` field in React
messages and ignores it. Everything else follows the pin map in the plan (section 5);
all pins and timings are in `dost/config.h`.

| File | What it does |
|---|---|
| `dost/config.h` | All pins and timings |
| `dost/sensors.*` | DHT22 every 2 s, LDR every 1 s (average of 8), one reading sent every second |
| `dost/faces.*` | The 16 faces with U8g2, blinking, glances, talking mouth, one text line, "DOST" boot screen |
| `preview/` | Draws the faces on the computer, without a board |
| `dost/actuators.*` | Beep patterns (short, double, alert) and RGB LED colour |
| `dost/audio.*` | INMP441 over I2S, 16000 samples a second, sent in small pieces while recording |
| `dost/messages.*` | Reads laptop commands, sends readings/touch/audio/ack/boot, offline behaviour |
| `dost/dost.ino` | Setup, touch pad on GPIO4, main loop |

The message format is in `docs/contracts.md`.

## Setup with arduino-cli

arduino-cli is installed in `~/.local/bin` (on Windows: `%USERPROFILE%\.local\bin\arduino-cli.exe`).
Add that folder to `PATH`, or call it by its full path.

One-time setup:

```sh
arduino-cli config init
arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index
arduino-cli core install esp32:esp32@3.0.0
arduino-cli lib install U8g2 "DHT sensor library" "Adafruit Unified Sensor" ArduinoJson
```

Library versions tested: U8g2 2.36.19, DHT sensor library 1.4.7, Adafruit Unified
Sensor 1.1.15, ArduinoJson 7.4.3. The core with its tools needs about 3 to 4 GB of disk.

(The Arduino IDE 2 works too: same board and libraries, see the plan, section 7.
ESP32Servo is not needed.)

## Compile

From the repo folder:

```sh
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/dost
```

## Look at the faces without a board

`preview/preview.py` compiles `dost/faces.cpp` for the computer with the real U8g2 drawing code
and saves every face as a picture. It shows what would be drawn; it is not a test of the screen.

```sh
pip install ziglang pillow
python firmware/preview/preview.py "%USERPROFILE%/Documents/Arduino/libraries/U8g2" preview-out
```

## Upload

Version 3.0.0 has **not been on a board yet**. The steps to check it are in `docs/V3_STATUS.md`.

Find the port, then upload:

```sh
arduino-cli board list
arduino-cli upload -p COM5 --fqbn esp32:esp32:esp32 firmware/dost
```

Replace `COM5` with the port from `board list` (on Linux, for example `/dev/ttyUSB0`).
If the upload can't connect, hold the board's **BOOT** button while it says
"Connecting...".

On Linux, a "permission denied" on the port means your user is not in the `dialout`
group. Run this once, then log out and back in:

```sh
sudo usermod -aG dialout $USER
```

## Monitor

```sh
arduino-cli monitor -p COM5 -c baudrate=921600
```

You should see `{"t":"boot","fw":"3.0.0","proto":2}` and then one reading a second, like
`{"t":"s","temp":24.6,"hum":41.2,"light":2310,"ok":true}`. After 10 s with no
messages from the laptop, Dost shows the offline face and a dim blue light.

Type commands to test without the laptop program (one line each):

```text
{"cmd":"ping"}
{"id":1,"face":"happy","text":"84","servo":"nod","buzz":"short","led":[0,200,0]}
{"id":2,"face":"sleepy","text":"","buzz":"double","led":[0,0,0]}
{"id":3,"face":"hot","buzz":"alert","led":[255,0,0]}
{"id":4,"face":"smug","talk":2000}
```

Dost answers each one with `{"t":"ack","id":N}`; an unknown face shows neutral.
Don't send `{"id":5,"cmd":"listen","sec":3}` from the monitor: it answers with raw
sound bytes, which the monitor shows as junk.

## Notes

- Touch: the pad counts as touched when `touchRead(4)` drops below `TOUCH_THRESHOLD`
  (30) for two checks in a row. Print `touchRead(4)` once to tune it for your wire or foil.
- Audio: `AUDIO_SHIFT` sets the mic volume (smaller = louder). Sound is 16-bit signed
  little-endian mono PCM.
- Sound clips pause readings for the length of the recording, as in the plan.
