// Just enough Arduino to run dost/faces.cpp on a computer (see preview.py).
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define PI 3.1415926535897932384626433832795
extern unsigned long clock_ms;
inline unsigned long millis() { return clock_ms; }
inline uint32_t esp_random() { return 1; }
inline void randomSeed(unsigned long) {}
long random(long high);
long random(long low, long high);
template <class T> T min(T a, T b) { return a < b ? a : b; }
template <class T> T max(T a, T b) { return a > b ? a : b; }
