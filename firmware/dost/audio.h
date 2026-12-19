// INMP441 mic over I2S. Records at 16000 samples a second and sends the sound
// in small pieces while it records.
#pragma once
#include <Arduino.h>

bool audioBegin();
// Sends {"t":"audio",...} then the raw 16-bit PCM bytes. Blocks for `sec` seconds:
// this is the only pause in the firmware.
void audioRecordAndSend(int sec);
// Sends {"t":"audio","rate":16000,"stream":true}, then pieces of sound, each a 2-byte length
// (little-endian) and that many bytes of PCM, and a length of 0 at the end. Stops when there
// was speech and then quietMs of quiet, when nothing was said for waitMs, or after maxSec.
void audioRecordUntilQuiet(int maxSec, int quietMs, int waitMs);
