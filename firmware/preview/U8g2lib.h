// The drawing calls of U8g2's C++ class that faces.cpp uses, on top of the real U8g2 C code.
#pragma once
#include <Arduino.h>
extern "C" {
#include <u8g2.h>
}
#define U8X8_PIN_NONE 255
extern u8g2_t screen;
void sent();

struct U8G2_SSD1306_128X64_NONAME_F_HW_I2C {
  U8G2_SSD1306_128X64_NONAME_F_HW_I2C(const u8g2_cb_t *, int, int, int) {}
  void setBusClock(long) {}
  void begin() {}
  void clearBuffer() { u8g2_ClearBuffer(&screen); }
  void sendBuffer() { sent(); }
  void setDrawColor(int c) { u8g2_SetDrawColor(&screen, c); }
  void setFont(const uint8_t *f) { u8g2_SetFont(&screen, f); }
  int getAscent() { return u8g2_GetAscent(&screen); }
  int getUTF8Width(const char *s) { return u8g2_GetUTF8Width(&screen, s); }
  int getStrWidth(const char *s) { return u8g2_GetStrWidth(&screen, s); }
  void drawStr(int x, int y, const char *s) { u8g2_DrawStr(&screen, x, y, s); }
  void drawUTF8(int x, int y, const char *s) { u8g2_DrawUTF8(&screen, x, y, s); }
  void drawBox(int x, int y, int w, int h) { u8g2_DrawBox(&screen, x, y, w, h); }
  void drawVLine(int x, int y, int h) { u8g2_DrawVLine(&screen, x, y, h); }
  void drawHLine(int x, int y, int w) { u8g2_DrawHLine(&screen, x, y, w); }
  void drawRBox(int x, int y, int w, int h, int r) { u8g2_DrawRBox(&screen, x, y, w, h, r); }
  void drawRFrame(int x, int y, int w, int h, int r) { u8g2_DrawRFrame(&screen, x, y, w, h, r); }
  void drawLine(int a, int b, int c, int d) { u8g2_DrawLine(&screen, a, b, c, d); }
  void drawTriangle(int a, int b, int c, int d, int e, int f) { u8g2_DrawTriangle(&screen, a, b, c, d, e, f); }
  void drawCircle(int x, int y, int r, int o = U8G2_DRAW_ALL) { u8g2_DrawCircle(&screen, x, y, r, o); }
  void drawDisc(int x, int y, int r, int o = U8G2_DRAW_ALL) { u8g2_DrawDisc(&screen, x, y, r, o); }
};
