#include "faces.h"
#include "config.h"
#include <U8g2lib.h>
#include <Wire.h>

static U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE, PIN_OLED_SCL, PIN_OLED_SDA);

static Face current = FACE_NEUTRAL;
static char text[TEXT_MAX_CHARS * 4 + 1] = "";
static bool dirty = true;

static bool booting = false;
static unsigned long bootEnd = 0;

static bool blinking = false;
static unsigned long nextBlink = 0;
static unsigned long blinkEnd = 0;

struct FaceName {
  const char *name;
  Face face;
};

static const FaceName FACE_NAMES[] = {
  {"happy", FACE_HAPPY},
  {"sad", FACE_SAD},
  {"sleepy", FACE_SLEEPY},
  {"confused", FACE_CONFUSED},
  {"hot", FACE_HOT},
  {"neutral", FACE_NEUTRAL},
  {"listening", FACE_LISTENING},
  {"offline", FACE_OFFLINE},
};

bool faceFromName(const char *name, Face *out) {
  if (name == nullptr) return false;
  for (const FaceName &f : FACE_NAMES) {
    if (strcmp(name, f.name) == 0) {
      *out = f.face;
      return true;
    }
  }
  return false;
}

static bool canBlink(Face f) {
  return f != FACE_SLEEPY && f != FACE_OFFLINE;
}

static void scheduleBlink(unsigned long now) {
  nextBlink = now + random(BLINK_MIN_MS, BLINK_MAX_MS + 1);
}

// ---------- drawing pieces ----------

static void eyesOpen(int h) {
  int y = 8 + (22 - h) / 2;
  u8g2.drawRBox(30, y, 20, h, 5);
  u8g2.drawRBox(78, y, 20, h, 5);
}

static void eyesClosed() {
  u8g2.drawBox(30, 19, 20, 3);
  u8g2.drawBox(78, 19, 20, 3);
}

static void mouthSmile() {
  u8g2.drawCircle(64, 30, 13, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
  u8g2.drawCircle(64, 30, 12, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
}

static void mouthFrown() {
  u8g2.drawCircle(64, 50, 11, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT);
  u8g2.drawCircle(64, 50, 10, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT);
}

static void mouthFlat(int w) {
  u8g2.drawBox(64 - w / 2, 41, w, 3);
}

static void mouthWavy() {
  u8g2.drawLine(50, 43, 57, 39);
  u8g2.drawLine(57, 39, 64, 43);
  u8g2.drawLine(64, 43, 71, 39);
  u8g2.drawLine(71, 39, 78, 43);
}

static void drawText() {
  if (text[0] == '\0') return;
  u8g2.setFont(u8g2_font_6x10_tf);
  int w = u8g2.getUTF8Width(text);
  int x = (128 - w) / 2;
  if (x < 0) x = 0;
  u8g2.drawUTF8(x, 63, text);
}

static void drawFace() {
  bool closed = blinking && canBlink(current);

  switch (current) {
    case FACE_HAPPY:
      if (closed) eyesClosed(); else eyesOpen(22);
      mouthSmile();
      break;

    case FACE_SAD:
      if (closed) eyesClosed(); else eyesOpen(18);
      mouthFrown();
      break;

    case FACE_SLEEPY:
      eyesClosed();
      mouthFlat(12);
      u8g2.setFont(u8g2_font_6x10_tf);
      u8g2.drawStr(106, 16, "z");
      u8g2.setFont(u8g2_font_7x13B_tf);
      u8g2.drawStr(114, 10, "Z");
      break;

    case FACE_CONFUSED:
      if (closed) {
        eyesClosed();
      } else {
        u8g2.drawRBox(30, 8, 20, 22, 5);
        u8g2.drawRBox(80, 13, 16, 14, 4);
      }
      mouthWavy();
      u8g2.setFont(u8g2_font_7x13B_tf);
      u8g2.drawStr(112, 14, "?");
      break;

    case FACE_HOT:
      if (closed) eyesClosed(); else eyesOpen(14);
      u8g2.drawCircle(64, 41, 6);
      // sweat drop
      u8g2.drawTriangle(108, 22, 116, 22, 112, 12);
      u8g2.drawDisc(112, 24, 4);
      break;

    case FACE_NEUTRAL:
      if (closed) eyesClosed(); else eyesOpen(22);
      mouthFlat(24);
      break;

    case FACE_LISTENING:
      if (closed) {
        eyesClosed();
      } else {
        u8g2.drawRBox(28, 6, 24, 26, 6);
        u8g2.drawRBox(76, 6, 24, 26, 6);
      }
      u8g2.drawCircle(64, 41, 5);
      break;

    case FACE_OFFLINE:
      u8g2.drawLine(32, 10, 48, 26);
      u8g2.drawLine(48, 10, 32, 26);
      u8g2.drawLine(80, 10, 96, 26);
      u8g2.drawLine(96, 10, 80, 26);
      mouthFlat(24);
      break;
  }
}

static void render() {
  u8g2.clearBuffer();
  if (booting) {
    u8g2.setFont(u8g2_font_logisoso24_tr);
    int w = u8g2.getStrWidth("DOST");
    u8g2.drawStr((128 - w) / 2, 44, "DOST");
  } else {
    drawFace();
    drawText();
  }
  u8g2.sendBuffer();
  dirty = false;
}

// ---------- public ----------

void facesBegin() {
  u8g2.setBusClock(400000);
  u8g2.begin();
  randomSeed(esp_random());
  scheduleBlink(millis());
}

void facesShowBoot() {
  booting = true;
  bootEnd = millis() + BOOT_SCREEN_MS;
  render();
}

static void endBoot() {
  if (booting) {
    booting = false;
    dirty = true;
  }
}

void facesSetFace(Face face) {
  endBoot();
  if (face != current) {
    current = face;
    blinking = false;
    dirty = true;
  }
}

Face facesGetFace() {
  return current;
}

void facesSetText(const char *t) {
  if (t == nullptr) t = "";
  // keep at most TEXT_MAX_CHARS characters (UTF-8 aware)
  char buf[sizeof(text)];
  size_t out = 0;
  int chars = 0;
  for (size_t i = 0; t[i] != '\0' && out < sizeof(buf) - 1; i++) {
    unsigned char c = (unsigned char)t[i];
    bool startsChar = (c & 0xC0) != 0x80;
    if (startsChar) {
      if (chars == TEXT_MAX_CHARS) break;
      chars++;
    }
    buf[out++] = t[i];
  }
  buf[out] = '\0';
  endBoot();
  if (strcmp(buf, text) != 0) {
    strcpy(text, buf);
    dirty = true;
  }
}

void facesUpdate(unsigned long now) {
  if (booting && (long)(now - bootEnd) >= 0) {
    booting = false;
    dirty = true;
  }

  if (!booting && canBlink(current)) {
    if (!blinking && (long)(now - nextBlink) >= 0) {
      blinking = true;
      blinkEnd = now + BLINK_DURATION_MS;
      dirty = true;
    } else if (blinking && (long)(now - blinkEnd) >= 0) {
      blinking = false;
      scheduleBlink(now);
      dirty = true;
    }
  }

  if (dirty) render();
}

void facesDrawNow() {
  render();
}
