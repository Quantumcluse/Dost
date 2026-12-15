// INMP441 mic over I2S. Records at 16000 samples a second and sends the sound
// in small pieces while it records.
#pragma once
#include <Arduino.h>

bool audioBegin();
// Sends {"t":"audio",...} then the raw 16-bit PCM bytes. Blocks for `sec` seconds:
// this is the only pause in the firmware.
void audioRecordAndSend(int sec);
