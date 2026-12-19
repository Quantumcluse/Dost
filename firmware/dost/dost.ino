// Dost: desk buddy firmware (ESP32 WROOM-32).
// Nothing here waits: each job checks the time with millis(), does a little work
// and moves on. The only pause is the recording started by a "listen" command.

#include "config.h"
#include "sensors.h"
#include "faces.h"
#include "actuators.h"
#include "audio.h"
#include "messages.h"

static unsigned long lastTouchCheck = 0;
static unsigned long lastTouchSent = 0;
static bool touchSeen = false;   // first low reading seen
static bool touchSentOnce = false;
static bool touchHeld = false;   // sent for this touch: the pad must be let go before the next

static void touchUpdate(unsigned long now) {
  if (now - lastTouchCheck < TOUCH_CHECK_MS) return;
  lastTouchCheck = now;

  bool low = touchRead(PIN_TOUCH) < TOUCH_THRESHOLD;
  if (!low) {
    touchSeen = false;
    touchHeld = false;
    return;
  }
  // a finger still on the pad after a recording is the same touch, not a new one
  if (touchHeld) return;
  // need two low readings in a row to count as a touch
  if (!touchSeen) {
    touchSeen = true;
    return;
  }
  if (touchSentOnce && now - lastTouchSent < TOUCH_DEBOUNCE_MS) return;

  messagesSendTouch();
  lastTouchSent = now;
  touchSentOnce = true;
  touchHeld = true;
}

void setup() {
  Serial.setRxBufferSize(SERIAL_RX_BUFFER);
  Serial.begin(SERIAL_BAUD);

  facesBegin();
  facesShowBoot();       // "DOST" for 1 s, then neutral
  actuatorsBegin();
  sensorsBegin();
  audioBegin();
  messagesBegin();

  messagesSendBoot();
}

void loop() {
  unsigned long now = millis();
  messagesUpdate(now);
  touchUpdate(now);
  sensorsUpdate(now);
  actuatorsUpdate(now);
  facesUpdate(now);
}
