// Prints every frame faces.cpp sends to the screen: "<ms>" and 64 lines of 128 characters.
// preview <face> <text> <talk ms> <seconds>
#include <stdlib.h>
#include <U8g2lib.h>
#include "../dost/faces.h"

unsigned long clock_ms = 1000;
u8g2_t screen;
static unsigned int seed = 7;
long random(long high) { seed = seed * 1103515245u + 12345u; return (seed >> 16) % high; }
long random(long low, long high) { return low + random(high - low); }

void sent() {
  const uint8_t *b = u8g2_GetBufferPtr(&screen);
  printf("%lu\n", clock_ms - 1000);
  for (int y = 0; y < 64; y++) {
    for (int x = 0; x < 128; x++) putchar(b[(y / 8) * 128 + x] >> (y % 8) & 1 ? '#' : '.');
    putchar('\n');
  }
}

static uint8_t none(u8x8_t *, uint8_t, uint8_t, void *) { return 1; }

int main(int, char **arg) {
  u8g2_Setup_ssd1306_i2c_128x64_noname_f(&screen, U8G2_R0, none, none);
  facesBegin();
  Face f;
  if (!faceFromName(arg[1], &f)) return 1;
  facesSetText(arg[2]);
  facesSetFace(f);
  facesTalk(atol(arg[3]));
  for (unsigned long end = clock_ms + atol(arg[4]) * 1000; clock_ms < end; clock_ms += 10) facesUpdate(clock_ms);
}
