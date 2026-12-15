#include "actuators.h"
#include "config.h"

// A pattern is a list of times: on, off, on, off, ...
static const uint16_t PATTERN_SHORT[] = {BEEP_MS};
static const uint16_t PATTERN_DOUBLE[] = {BEEP_MS, BEEP_GAP_MS, BEEP_MS};
static const uint16_t PATTERN_ALERT[] = {BEEP_MS, BEEP_GAP_MS, BEEP_MS, BEEP_GAP_MS, BEEP_MS};

static const uint16_t *pattern = nullptr;
static uint8_t patternLen = 0;
static uint8_t step = 0;
static unsigned long stepEnd = 0;

static void buzzer(bool on) {
  digitalWrite(PIN_BUZZER, on ? HIGH : LOW);
}

void actuatorsBegin() {
  pinMode(PIN_BUZZER, OUTPUT);
  buzzer(false);
  ledcAttach(PIN_LED_R, LED_PWM_FREQ, LED_PWM_BITS);
  ledcAttach(PIN_LED_G, LED_PWM_FREQ, LED_PWM_BITS);
  ledcAttach(PIN_LED_B, LED_PWM_FREQ, LED_PWM_BITS);
  ledSet(0, 0, 0);
}

void beepStart(Beep p) {
  switch (p) {
    case BEEP_SHORT:  pattern = PATTERN_SHORT;  patternLen = 1; break;
    case BEEP_DOUBLE: pattern = PATTERN_DOUBLE; patternLen = 3; break;
    case BEEP_ALERT:  pattern = PATTERN_ALERT;  patternLen = 5; break;
    default:
      pattern = nullptr;
      patternLen = 0;
      buzzer(false);
      return;
  }
  step = 0;
  stepEnd = millis() + pattern[0];
  buzzer(true);
}

bool beepFromName(const char *name, Beep *out) {
  if (name == nullptr) return false;
  if (strcmp(name, "short") == 0)  { *out = BEEP_SHORT;  return true; }
  if (strcmp(name, "double") == 0) { *out = BEEP_DOUBLE; return true; }
  if (strcmp(name, "alert") == 0)  { *out = BEEP_ALERT;  return true; }
  if (strcmp(name, "none") == 0)   { *out = BEEP_NONE;   return true; }
  return false;
}

void actuatorsUpdate(unsigned long now) {
  if (pattern == nullptr) return;
  if ((long)(now - stepEnd) < 0) return;
  step++;
  if (step >= patternLen) {
    pattern = nullptr;
    buzzer(false);
    return;
  }
  stepEnd = now + pattern[step];
  buzzer(step % 2 == 0);  // even steps are "on"
}

void ledSet(uint8_t r, uint8_t g, uint8_t b) {
  ledcWrite(PIN_LED_R, r);
  ledcWrite(PIN_LED_G, g);
  ledcWrite(PIN_LED_B, b);
}
