#include "sensors.h"
#include "config.h"
#include "messages.h"
#include <DHT.h>

static DHT dht(PIN_DHT, DHT22);

static float temp = NAN;
static float hum = NAN;
static bool dhtOk = false;
static int light = 0;

static unsigned long lastDht = 0;
static unsigned long lastLdr = 0;
static unsigned long lastSend = 0;

static void readDht() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  // A DHT22 that is broken or badly connected answers with zeros. 0 % humidity doesn't exist.
  dhtOk = !isnan(t) && !isnan(h) && h > 0;
  if (dhtOk) {
    temp = t;
    hum = h;
  }
}

static void readLdr() {
  uint32_t sum = 0;
  for (int i = 0; i < LDR_SAMPLES; i++) {
    sum += analogRead(PIN_LDR);
  }
  light = sum / LDR_SAMPLES;
}

void sensorsBegin() {
  dht.begin();
  analogReadResolution(12);
  pinMode(PIN_LDR, INPUT);
  readLdr();
  unsigned long now = millis();
  lastDht = now;
  lastLdr = now;
  lastSend = now;
}

void sensorsUpdate(unsigned long now) {
  if (now - lastDht >= DHT_INTERVAL_MS) {
    lastDht = now;
    readDht();
  }
  if (now - lastLdr >= LDR_INTERVAL_MS) {
    lastLdr = now;
    readLdr();
  }
  if (now - lastSend >= READING_INTERVAL_MS) {
    lastSend = now;
    messagesSendReading(temp, hum, light, dhtOk);
  }
}
