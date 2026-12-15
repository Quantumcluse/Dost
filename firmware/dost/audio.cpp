#include "audio.h"
#include "config.h"
#include "messages.h"
#include <ESP_I2S.h>

static I2SClass i2s;
static bool ready = false;

bool audioBegin() {
  i2s.setPins(PIN_MIC_SCK, PIN_MIC_WS, -1, PIN_MIC_SD);
  ready = i2s.begin(I2S_MODE_STD, AUDIO_RATE, I2S_DATA_BIT_WIDTH_32BIT,
                    I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  return ready;
}

static int16_t toPcm16(int32_t s) {
  int32_t v = s >> AUDIO_SHIFT;
  if (v > 32767) v = 32767;
  if (v < -32768) v = -32768;
  return (int16_t)v;
}

void audioRecordAndSend(int sec) {
  if (sec < AUDIO_MIN_SEC) sec = AUDIO_MIN_SEC;
  if (sec > AUDIO_MAX_SEC) sec = AUDIO_MAX_SEC;

  const uint32_t totalSamples = (uint32_t)sec * AUDIO_RATE;
  messagesSendAudioHeader(AUDIO_RATE, totalSamples * 2);

  static int32_t raw[AUDIO_CHUNK];
  static int16_t pcm[AUDIO_CHUNK];

  uint32_t sent = 0;
  const unsigned long deadline = millis() + (unsigned long)sec * 1000UL + 1000UL;

  while (sent < totalSamples) {
    uint32_t want = totalSamples - sent;
    if (want > AUDIO_CHUNK) want = AUDIO_CHUNK;

    size_t got = 0;
    if (ready && (long)(millis() - deadline) < 0) {
      got = i2s.readBytes((char *)raw, want * sizeof(int32_t)) / sizeof(int32_t);
    }

    if (got == 0) {
      // Mic missing or too slow: send silence so the laptop always gets every byte.
      memset(pcm, 0, want * sizeof(int16_t));
      got = want;
    } else {
      for (size_t i = 0; i < got; i++) pcm[i] = toPcm16(raw[i]);
    }

    Serial.write((const uint8_t *)pcm, got * sizeof(int16_t));
    sent += got;
  }
  Serial.flush();
}
