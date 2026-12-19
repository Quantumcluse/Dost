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

// Loudness of one piece of sound, without the slow drift and the hum: two one-pole high-pass
// filters at VOICE_HIGHPASS_HZ. The filter state carries over from piece to piece.
struct VoiceMeter {
  float a = expf(-2.0f * PI * VOICE_HIGHPASS_HZ / AUDIO_RATE);
  float x1 = 0, y1 = 0, x2 = 0, y2 = 0;

  float level(const int16_t *pcm, size_t n) {
    float sum = 0;
    for (size_t i = 0; i < n; i++) {
      float s = pcm[i];
      float h1 = a * (y1 + s - x1);
      x1 = s;
      y1 = h1;
      float h2 = a * (y2 + h1 - x2);
      x2 = h1;
      y2 = h2;
      sum += h2 * h2;
    }
    return n ? sqrtf(sum / n) : 0;
  }
};

static void sendPiece(const int16_t *pcm, uint16_t samples) {
  uint16_t bytes = samples * sizeof(int16_t);
  uint8_t len[2] = {(uint8_t)(bytes & 0xFF), (uint8_t)(bytes >> 8)};
  Serial.write(len, 2);
  if (bytes) Serial.write((const uint8_t *)pcm, bytes);
}

void audioRecordUntilQuiet(int maxSec, int quietMs, int waitMs) {
  if (maxSec < AUDIO_MIN_SEC) maxSec = AUDIO_MIN_SEC;
  if (maxSec > STREAM_MAX_SEC) maxSec = STREAM_MAX_SEC;
  if (quietMs < 200) quietMs = 200;
  if (waitMs < 1000) waitMs = 1000;

  messagesSendStreamHeader(AUDIO_RATE);

  static int32_t raw[AUDIO_CHUNK];
  static int16_t pcm[AUDIO_CHUNK];
  VoiceMeter meter;

  const uint32_t maxSamples = (uint32_t)maxSec * AUDIO_RATE;
  const unsigned long deadline = millis() + (unsigned long)maxSec * 1000UL + 1000UL;
  uint32_t sent = 0;
  float quietLevel = -1;        // the quiet room, learnt while recording
  bool spoke = false;
  uint32_t quietSamples = 0;    // since the last speech

  while (sent < maxSamples) {
    uint32_t want = maxSamples - sent;
    if (want > AUDIO_CHUNK) want = AUDIO_CHUNK;

    size_t got = 0;
    if (ready && (long)(millis() - deadline) < 0) {
      got = i2s.readBytes((char *)raw, want * sizeof(int32_t)) / sizeof(int32_t);
    }
    if (got == 0) {
      memset(pcm, 0, want * sizeof(int16_t));   // mic missing or too slow: silence
      got = want;
    } else {
      for (size_t i = 0; i < got; i++) pcm[i] = toPcm16(raw[i]);
    }
    sendPiece(pcm, got);
    sent += got;

    float level = meter.level(pcm, got);
    uint32_t ms = sent * 1000UL / AUDIO_RATE;
    if (ms < VOICE_SKIP_MS) continue;
    // the quiet room: the quietest piece so far, allowed to rise slowly (about 13 % a second)
    quietLevel = quietLevel < 0 ? level : min(quietLevel * 1.002f, level);
    float speech = max(quietLevel * VOICE_FACTOR, VOICE_MIN_LEVEL);
    if (level > speech) {
      spoke = true;
      quietSamples = 0;
    } else if (spoke) {
      quietSamples += got;
      if (quietSamples * 1000UL / AUDIO_RATE >= (uint32_t)quietMs) break;   // you stopped
    } else if (ms >= (uint32_t)waitMs) {
      break;                                                              // nothing said
    }
  }
  sendPiece(pcm, 0);
  Serial.flush();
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
