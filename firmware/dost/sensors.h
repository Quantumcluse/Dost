// DHT22 every 2 s, LDR every 1 s (average of 8), one reading sent every second.
#pragma once
#include <Arduino.h>

void sensorsBegin();
void sensorsUpdate(unsigned long now);
