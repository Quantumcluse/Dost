#include "faces.h"
#include "config.h"
#include <U8g2lib.h>
#include <Wire.h>

static U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE, PIN_OLED_SCL, PIN_OLED_SDA);

static Face current = FACE_NEUTRAL;
static char text[TEXT_BUF_CHARS * 2 + 1] = "";
static bool dirty = true;

static bool booting = false;
static unsigned long bootEnd = 0;

static bool blinking = false;
static unsigned long nextBlink = 0;
static unsigned long blinkEnd = 0;

static uint16_t frame = 0;            // animation step for the music and laughing faces
static unsigned long nextFrame = 0;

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
  {"angry", FACE_ANGRY},
  {"music", FACE_MUSIC},
  {"joke", FACE_JOKE},
  {"laugh", FACE_LAUGH},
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
  return f != FACE_SLEEPY && f != FACE_OFFLINE && f != FACE_MUSIC &&
         f != FACE_JOKE && f != FACE_LAUGH;
}

static bool animated(Face f) {
  return f == FACE_MUSIC || f == FACE_LAUGH;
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

// Splits text into lines that fit the screen. Returns the number of lines, or
// maxLines + 1 if it doesn't fit.
static int wrapLines(const char *s, char lines[][64], int maxLines) {
  int n = 0;
  char cur[64] = "";
  const char *p = s;
  while (*p) {
    while (*p == ' ') p++;
    if (!*p) break;
    const char *w = p;
    while (*p && *p != ' ') p++;
    int wl = p - w;
    if (wl > 40) wl = 40;
    char cand[64];
    if (cur[0]) snprintf(cand, sizeof cand, "%s %.*s", cur, wl, w);
    else snprintf(cand, sizeof cand, "%.*s", wl, w);
    if (cur[0] && u8g2.getUTF8Width(cand) > 124) {
      if (n >= maxLines) return maxLines + 1;
      strcpy(lines[n++], cur);
      snprintf(cur, sizeof cur, "%.*s", wl, w);
    } else {
      strcpy(cur, cand);
    }
  }
  if (cur[0]) {
    if (n >= maxLines) return maxLines + 1;
    strcpy(lines[n++], cur);
  }
  return n;
}

// The joke on its own, centred, in the biggest font that fits.
static void drawJoke() {
  static char lines[6][64];
  u8g2.setFont(u8g2_font_7x13_tf);
  int lh = 14;
  int n = wrapLines(text, lines, 4);
  if (n > 4) {
    u8g2.setFont(u8g2_font_6x10_tf);
    lh = 10;
    n = wrapLines(text, lines, 6);
    if (n > 6) n = 6;
  }
  int ascent = u8g2.getAscent();
  int top = (64 - n * lh) / 2;
  for (int i = 0; i < n; i++) {
    int w = u8g2.getUTF8Width(lines[i]);
    int x = (128 - w) / 2;
    if (x < 0) x = 0;
    u8g2.drawUTF8(x, top + ascent + i * lh, lines[i]);
  }
}

static void drawAngry(bool closed) {
  if (closed) {
    eyesClosed();
  } else {
    u8g2.drawRBox(30, 10, 20, 20, 5);
    u8g2.drawRBox(78, 10, 20, 20, 5);
    // cut the inner top corners so the eyes glare
    u8g2.setDrawColor(0);
    u8g2.drawTriangle(30, 9, 51, 9, 51, 19);
    u8g2.drawTriangle(77, 9, 98, 9, 77, 19);
    u8g2.setDrawColor(1);
  }
  // eyebrows slanting down towards the middle
  for (int t = 0; t < 3; t++) {
    u8g2.drawLine(26, 2 + t, 52, 10 + t);
    u8g2.drawLine(76, 10 + t, 102, 2 + t);
  }
  mouthFrown();
}

// Eyes rolling round in circles, a smile, and sound bars dancing along the bottom.
static void drawMusic() {
  float a = frame * 0.35f;
  int dx = (int)(5 * cosf(a));
  int dy = (int)(5 * sinf(a));
  u8g2.drawRFrame(28, 4, 24, 26, 7);
  u8g2.drawRFrame(76, 4, 24, 26, 7);
  u8g2.drawDisc(40 + dx, 17 + dy, 4);
  u8g2.drawDisc(88 + dx, 17 + dy, 4);
  u8g2.drawCircle(64, 30, 9, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
  for (int i = 0; i < 9; i++) {
    float v = (1.0f + sinf(frame * 0.6f + i * 0.9f)) / 2.0f;   // 0..1
    int h = 3 + (int)(v * 12);
    u8g2.drawBox(2 + i * 14, 64 - h, 10, h);
  }
}

// Eyes squeezed shut, mouth wide open, bouncing, with "HA" popping up.
static void drawLaugh() {
  int b = (frame / 2) % 2 ? 2 : 0;
  for (int t = 0; t < 2; t++) {
    u8g2.drawLine(30, 18 + b + t, 40, 10 + b + t);
    u8g2.drawLine(40, 10 + b + t, 50, 18 + b + t);
    u8g2.drawLine(78, 18 + b + t, 88, 10 + b + t);
    u8g2.drawLine(88, 10 + b + t, 98, 18 + b + t);
  }
  u8g2.drawDisc(64, 26 + b, 13, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
  u8g2.setFont(u8g2_font_6x10_tf);
  if ((frame / 3) % 2) u8g2.drawStr(2, 10, "HA");
  else u8g2.drawStr(112, 10, "HA");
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

    case FACE_ANGRY:
      drawAngry(closed);
      break;

    case FACE_MUSIC:
      drawMusic();
      break;

    case FACE_LAUGH:
      drawLaugh();
      break;

    case FACE_JOKE:
      break;  // drawn by drawJoke()
  }
}

static void render() {
  u8g2.clearBuffer();
  if (booting) {
    u8g2.setFont(u8g2_font_logisoso24_tr);
    int w = u8g2.getStrWidth("DOST");
    u8g2.drawStr((128 - w) / 2, 44, "DOST");
  } else if (current == FACE_JOKE) {
    drawJoke();
  } else {
    drawFace();
    if (current != FACE_MUSIC) drawText();   // the music face uses the bottom for its bars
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
  // keep at most TEXT_BUF_CHARS characters (UTF-8 aware)
  char buf[sizeof(text)];
  size_t out = 0;
  int chars = 0;
  for (size_t i = 0; t[i] != '\0' && out < sizeof(buf) - 1; i++) {
    unsigned char c = (unsigned char)t[i];
    bool startsChar = (c & 0xC0) != 0x80;
    if (startsChar) {
      if (chars == TEXT_BUF_CHARS) break;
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

  if (!booting && animated(current) && (long)(now - nextFrame) >= 0) {
    frame++;
    nextFrame = now + ANIM_FRAME_MS;
    dirty = true;
  }

  if (dirty) render();
}

void facesDrawNow() {
  render();
}
