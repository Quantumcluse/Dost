// Beep patterns and LED colour. (No servo on this hardware.)
#pragma once
#include <Arduino.h>

enum Beep { BEEP_NONE, BEEP_SHORT, BEEP_DOUBLE, BEEP_ALERT };

void actuatorsBegin();
void actuatorsUpdate(unsigned long now);  // runs beep patterns without waiting

void beepStart(Beep pattern);
bool beepFromName(const char *name, Beep *out);  // false if unknown

void ledSet(uint8_t r, uint8_t g, uint8_t b);
