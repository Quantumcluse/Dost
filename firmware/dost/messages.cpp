#include "messages.h"
#include "config.h"
#include "faces.h"
#include "actuators.h"
#include "audio.h"
#include <ArduinoJson.h>

static char line[MSG_MAX_LEN];
static size_t lineLen = 0;
static bool lineTooLong = false;

static unsigned long lastRx = 0;
static bool offline = false;

// ---------- sending ----------

static void sendDoc(JsonDocument &doc) {
  serializeJson(doc, Serial);
  Serial.print('\n');
}

void messagesSendBoot() {
  Serial.print('\n');   // ends the boot loader's noise, so this line arrives whole
  JsonDocument doc;
  doc["t"] = "boot";
  doc["fw"] = FW_VERSION;
  doc["proto"] = PROTO_VERSION;
  sendDoc(doc);
}

void messagesSendTouch() {
  JsonDocument doc;
  doc["t"] = "touch";
  sendDoc(doc);
}

void messagesSendAck(long id) {
  JsonDocument doc;
  doc["t"] = "ack";
  doc["id"] = id;
  sendDoc(doc);
}

void messagesSendReading(float temp, float hum, int light, bool ok) {
  JsonDocument doc;
  doc["t"] = "s";
  if (ok) {
    doc["temp"] = roundf(temp * 10.0f) / 10.0f;
    doc["hum"] = roundf(hum * 10.0f) / 10.0f;
  } else {
    doc["temp"] = nullptr;
    doc["hum"] = nullptr;
  }
  doc["light"] = light;
  doc["ok"] = ok;
  doc["proto"] = PROTO_VERSION;   // the laptop may have missed the boot message
  sendDoc(doc);
}

void messagesSendStreamHeader(uint32_t rate) {
  JsonDocument doc;
  doc["t"] = "audio";
  doc["rate"] = rate;
  doc["stream"] = true;
  sendDoc(doc);
}

void messagesSendAudioHeader(uint32_t rate, uint32_t bytes) {
  JsonDocument doc;
  doc["t"] = "audio";
  doc["rate"] = rate;
  doc["bytes"] = bytes;
  sendDoc(doc);
}

// ---------- handling ----------

static void showNeutral() {
  facesSetFace(FACE_NEUTRAL);
  facesDrawNow();
}

static void handleReact(JsonDocument &doc, long id) {
  // "servo" is accepted and ignored: this hardware has no servo.

  if (doc["face"].is<const char *>()) {
    Face f;
    if (!faceFromName(doc["face"].as<const char *>(), &f)) f = FACE_NEUTRAL;
    facesSetFace(f);
  } else if (!doc["face"].isNull()) {
    facesSetFace(FACE_NEUTRAL);
  }

  if (doc["text"].is<const char *>()) {
    facesSetText(doc["text"].as<const char *>());
  }

  JsonArray led = doc["led"].as<JsonArray>();
  if (!led.isNull() && led.size() == 3) {
    int c[3];
    for (int i = 0; i < 3; i++) {
      int v = led[i].is<int>() ? led[i].as<int>() : 0;
      c[i] = constrain(v, 0, 255);
    }
    ledSet(c[0], c[1], c[2]);
  }

  if (doc["buzz"].is<const char *>()) {
    Beep b;
    if (beepFromName(doc["buzz"].as<const char *>(), &b)) beepStart(b);
  }

  // how long the laptop will be speaking, in ms (0: it stopped)
  if (doc["talk"].is<long>()) {
    long ms = doc["talk"].as<long>();
    facesTalk(ms > 0 ? ms : 0);
  }

  facesDrawNow();
  messagesSendAck(id);
}

static void handleListen(JsonDocument &doc) {
  int sec = doc["sec"].is<int>() ? doc["sec"].as<int>() : 3;
  Face before = facesGetFace();

  facesTalk(0);
  facesSetFace(FACE_LISTENING);
  facesDrawNow();
  if (doc["id"].is<long>()) messagesSendAck(doc["id"].as<long>());

  if (doc["quiet_ms"].is<int>()) {
    // until you stop talking; "sec" is the longest it may take
    int waitMs = doc["wait_ms"].is<int>() ? doc["wait_ms"].as<int>() : 4000;
    audioRecordUntilQuiet(sec, doc["quiet_ms"].as<int>(), waitMs);
  } else {
    audioRecordAndSend(sec);
  }

  facesSetFace(before);
  facesDrawNow();
}

static void comeBackOnline() {
  if (!offline) return;
  offline = false;
  ledSet(0, 0, 0);
  if (facesGetFace() == FACE_OFFLINE) {
    facesSetFace(FACE_NEUTRAL);
    facesSetText("");
  }
}

static void handleLine(const char *text) {
  JsonDocument doc;
  if (deserializeJson(doc, text) != DeserializationError::Ok) return;  // not JSON: ignore
  if (!doc.is<JsonObject>()) return;

  lastRx = millis();
  comeBackOnline();

  if (doc["cmd"].is<const char *>()) {
    const char *cmd = doc["cmd"].as<const char *>();
    if (strcmp(cmd, "ping") == 0) return;
    if (strcmp(cmd, "listen") == 0) {
      handleListen(doc);
      return;
    }
    showNeutral();  // unknown command
    return;
  }

  if (doc["id"].is<long>()) {
    handleReact(doc, doc["id"].as<long>());
    return;
  }

  showNeutral();  // nothing we understand
}

// ---------- public ----------

void messagesBegin() {
  lastRx = millis();
}

void messagesUpdate(unsigned long now) {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (!lineTooLong && lineLen > 0) {
        line[lineLen] = '\0';
        handleLine(line);
      }
      lineLen = 0;
      lineTooLong = false;
      continue;
    }
    if (lineLen < MSG_MAX_LEN - 1) {
      line[lineLen++] = c;
    } else {
      lineTooLong = true;  // drop the whole line
    }
  }

  now = millis();
  if (!offline && now - lastRx >= OFFLINE_TIMEOUT_MS) {
    offline = true;
    facesTalk(0);
    facesSetFace(FACE_OFFLINE);
    facesSetText("");
    ledSet(OFFLINE_LED_R, OFFLINE_LED_G, OFFLINE_LED_B);
  }
}
