// All pins and timings for Dost.
#pragma once

#define FW_VERSION    "3.2.0"
#define PROTO_VERSION 4       // 2: smug, curious, thinking, love and "talk"; 3: Saathi faces and
                              // "transform"; 4: recording that stops when you stop talking
                              // (docs/contracts.md)

// ---------- Pins (plan section 5) ----------
// OLED screen (SSD1306, I2C)
#define PIN_OLED_SDA 21
#define PIN_OLED_SCL 22

// INMP441 mic (I2S). L/R is tied to GND, so it sends on the left slot.
#define PIN_MIC_SCK 33
#define PIN_MIC_WS  25
#define PIN_MIC_SD  32

// DHT22
#define PIN_DHT 27

// LDR to 3V3, 10k from GPIO34 to GND: brighter = higher reading
#define PIN_LDR 34

// Active buzzer
#define PIN_BUZZER 19

// RGB LED, common cathode, each leg through 220 ohm
#define PIN_LED_R 16
#define PIN_LED_G 17
#define PIN_LED_B 18

// Touch pad (bare wire or foil), touch channel T0
#define PIN_TOUCH 4

// ---------- USB link ----------
#define SERIAL_BAUD       921600
#define SERIAL_RX_BUFFER  1024
#define MSG_MAX_LEN       384

// ---------- Sensors ----------
#define DHT_INTERVAL_MS     2000
#define LDR_INTERVAL_MS     1000
#define LDR_SAMPLES         8
#define READING_INTERVAL_MS 1000

// ---------- Faces ----------
#define BOOT_SCREEN_MS     1000
#define BLINK_MIN_MS       3000
#define BLINK_MAX_MS       6000
#define BLINK_DURATION_MS  150
#define TEXT_MAX_CHARS     21    // one line under a face
#define TEXT_BUF_CHARS     120   // longest text kept (a joke fills the screen)
#define ANIM_FRAME_MS      100   // music, laughing, thinking and talking move this often
#define GLANCE_MIN_MS      6000  // a look to the side, this often while nothing is going on
#define GLANCE_MAX_MS      15000
#define GLANCE_MS          900
#define TALK_MAX_MS        60000 // longest "talk" accepted

// ---------- Buzzer ----------
#define BEEP_MS      80
#define BEEP_GAP_MS  80

// ---------- LED ----------
#define LED_PWM_FREQ  5000
#define LED_PWM_BITS  8

// ---------- Behaviour ----------
#define OFFLINE_TIMEOUT_MS  10000
#define OFFLINE_LED_R 0
#define OFFLINE_LED_G 0
#define OFFLINE_LED_B 20

// Touch: touchRead() drops when the pad is touched
#define TOUCH_THRESHOLD     30
#define TOUCH_CHECK_MS      50
#define TOUCH_DEBOUNCE_MS   3000

// ---------- Audio ----------
#define AUDIO_RATE        16000
#define AUDIO_MIN_SEC     1
#define AUDIO_MAX_SEC     5
#define AUDIO_CHUNK       256   // samples read from I2S per piece
#define AUDIO_SHIFT       14    // 32-bit I2S sample -> 16-bit PCM (gain)

// Recording until you stop talking ("listen" with "quiet_ms")
#define STREAM_MAX_SEC    8     // never longer than this
#define VOICE_SKIP_MS     256   // the mic's first moments are noisy: not judged
#define VOICE_HIGHPASS_HZ 300   // the mic drifts slowly and the mains hums: judged above this
#define VOICE_FACTOR      3.0f  // speech: this many times louder than the quiet room
#define VOICE_MIN_LEVEL   40.0f // and at least this loud. Measured 2026-12-19: quiet room
                                // 17-25, the laptop speaking 1 m away 70-130
