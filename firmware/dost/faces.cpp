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

static uint16_t frame = 0;            // animation step, starts at 0 with every new face
static unsigned long nextFrame = 0;

static bool talking = false;
static unsigned long talkEnd = 0;

static int gaze = 0;                  // how far the eyes look to the side now, in pixels
static unsigned long nextGlance = 0;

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
  {"smug", FACE_SMUG},
  {"curious", FACE_CURIOUS},
  {"thinking", FACE_THINKING},
  {"love", FACE_LOVE},
  {"saathi", FACE_SAATHI},
  {"saathi_read", FACE_SAATHI_READ},
  {"saathi_think", FACE_SAATHI_THINK},
  {"saathi_write", FACE_SAATHI_WRITE},
  {"saathi_smug", FACE_SAATHI_SMUG},
  {"saathi_shock", FACE_SAATHI_SHOCK},
  {"transform", FACE_TRANSFORM},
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
         f != FACE_JOKE && f != FACE_LAUGH && f != FACE_LOVE && f != FACE_TRANSFORM &&
         f != FACE_SAATHI_READ && f != FACE_SAATHI_WRITE;
}

static bool animated(Face f) {
  return f == FACE_MUSIC || f == FACE_JOKE || f == FACE_LAUGH || f == FACE_SMUG || f == FACE_THINKING ||
         f == FACE_LOVE || f == FACE_SAATHI_READ || f == FACE_SAATHI_THINK ||
         f == FACE_SAATHI_WRITE || f == FACE_SAATHI_SMUG || f == FACE_TRANSFORM;
}

// Only these two look around by themselves; every other face means something.
static bool canGlance(Face f) {
  return f == FACE_NEUTRAL || f == FACE_HAPPY;
}

static void scheduleGlance(unsigned long now) {
  nextGlance = now + random(GLANCE_MIN_MS, GLANCE_MAX_MS + 1);
}

static void scheduleBlink(unsigned long now) {
  nextBlink = now + random(BLINK_MIN_MS, BLINK_MAX_MS + 1);
}

// ---------- drawing pieces ----------

static void eyesOpen(int h) {
  int y = 8 + (22 - h) / 2;
  u8g2.drawRBox(30 + gaze, y, 20, h, 5);
  u8g2.drawRBox(78 + gaze, y, 20, h, 5);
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

// The mouth while speaking: opens and closes with a rhythm that doesn't look mechanical.
static void mouthTalking() {
  static const uint8_t OPEN[] = {3, 8, 5, 10, 4, 7, 11, 5, 9, 3, 6};
  int h = OPEN[frame % sizeof(OPEN)];
  int w = 22 - h / 2;
  u8g2.drawRBox(64 - w / 2, 42 - h / 2, w, h, h > 5 ? 3 : 1);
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
static void drawJokeTextOnly() {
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

// A small cheeky face for the top of the screen while he tells a joke: one eye winks, the
// other's eyebrow bobs up and down, and a lopsided grin (or a small talking mouth).
static void drawJokeFace() {
  int lift = (frame / 4) % 2 ? 2 : 0;   // the eyebrow goes up and down
  // open eye with the raised eyebrow
  u8g2.drawRBox(28, 9, 18, 14, 4);
  for (int t = 0; t < 2; t++) u8g2.drawLine(25, 5 - lift + t, 49, 2 - lift + t);
  // winking eye: a happy arc
  for (int t = 0; t < 2; t++) {
    u8g2.drawLine(82, 17 + t, 91, 10 + t);
    u8g2.drawLine(91, 10 + t, 100, 17 + t);
  }
  if (talking) {
    static const uint8_t OPEN[] = {2, 5, 3, 6, 3, 4, 6, 3, 5, 2, 4};
    int h = OPEN[frame % sizeof(OPEN)];
    u8g2.drawRBox(64 - 6, 24 - h / 2, 12, h, h > 3 ? 2 : 0);
  } else {
    // a grin pulled up on one side
    u8g2.drawCircle(64, 20, 7, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
    u8g2.drawCircle(64, 20, 6, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
    u8g2.drawLine(71, 20, 74, 17);
    u8g2.drawLine(70, 20, 73, 17);
  }
}

// The joke: the cheeky face on top and the question under it. A question too long to fit
// under the face fills the whole screen instead.
static void drawJoke() {
  static char lines[4][64];
  const int top = 31;                    // the face uses the rows above this
  u8g2.setFont(u8g2_font_6x10_tf);
  int lh = 10;
  int n = wrapLines(text, lines, 3);
  if (n > 3) {
    u8g2.setFont(u8g2_font_5x8_tf);
    lh = 8;
    n = wrapLines(text, lines, 4);
    if (n > 4) {
      drawJokeTextOnly();
      return;
    }
  }
  drawJokeFace();
  int ascent = u8g2.getAscent();
  int y0 = top + (64 - top - n * lh) / 2;
  for (int i = 0; i < n; i++) {
    int w = u8g2.getUTF8Width(lines[i]);
    int x = (128 - w) / 2;
    if (x < 0) x = 0;
    u8g2.drawUTF8(x, y0 + ascent + i * lh, lines[i]);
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
  if (talking) mouthTalking(); else mouthFrown();
}

// A thick arch, open at the bottom: closed, happy eyes and the headband.
static void arch(int x, int y, int r, int thick, float from, float to) {
  const int STEPS = r > 20 ? 18 : 8;
  for (int t = 0; t < thick; t++) {
    int px = 0, py = 0;
    for (int i = 0; i <= STEPS; i++) {
      float a = from + (to - from) * i / STEPS;
      int nx = x + (int)roundf((r - t) * cosf(a));
      int ny = y + (int)roundf((r - t) * sinf(a));
      // above the screen would wrap round: U8g2's coordinates have no minus
      if (i && py >= 0 && ny >= 0) u8g2.drawLine(px, py, nx, ny);
      px = nx;
      py = ny;
    }
  }
}

static void drawNote(int x, int y, bool two) {
  u8g2.drawDisc(x + 2, y + 9, 2);
  u8g2.drawVLine(x + 4, y, 9);
  if (two) {
    u8g2.drawDisc(x + 9, y + 8, 2);
    u8g2.drawVLine(x + 11, y - 1, 9);
    u8g2.drawLine(x + 4, y, x + 11, y - 1);
    u8g2.drawLine(x + 4, y + 1, x + 11, y);
  } else {
    u8g2.drawLine(x + 4, y, x + 7, y + 3);
    u8g2.drawLine(x + 4, y + 1, x + 7, y + 4);
  }
}

// Headphones on, eyes closed, head swaying slowly, notes floating up on both sides. The
// speed is always the same: Dost gets no sound or tempo from Spotify.
static void drawMusic() {
  float p = 2 * PI * frame / 20.0f;                    // one sway in 2 s
  int cx = 64 + (int)roundf(5 * sinf(p));
  int tilt = (int)roundf(3 * sinf(p));
  int drop = frame < 4 ? (4 - frame) * 8 : 0;          // the headphones come down first

  arch(cx, 35 - drop, 34, 3, PI * 1.07f, PI * 1.93f);
  int cup = max(0, 22 - drop);
  u8g2.drawRBox(cx - 40, max(0, cup - tilt), 10, 22, 4);
  u8g2.drawRBox(cx + 31, max(0, cup + tilt), 10, 22, 4);

  arch(cx - 15, 31 - tilt / 2, 8, 3, PI * 1.1f, PI * 1.9f);
  arch(cx + 15, 31 + tilt / 2, 8, 3, PI * 1.1f, PI * 1.9f);
  if (talking) {
    mouthTalking();
  } else {
    u8g2.drawCircle(cx, 42, 9, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
    u8g2.drawCircle(cx, 41, 9, U8G2_DRAW_LOWER_LEFT | U8G2_DRAW_LOWER_RIGHT);
  }

  if (frame < 6) return;
  for (int i = 0; i < 2; i++) {
    int step = (frame + i * 14) % 30;
    int y = 48 - (step * 46) / 30;
    int x = (i ? 114 : 3) + (int)roundf(1.5f * sinf(step * 0.4f));
    drawNote(x, y, i == 1);
  }
}

// Half-closed eyes that slide sideways, one raised eyebrow, half a smile.
static void drawSmug(bool closed) {
  int look = frame < 2 ? 0 : (frame < 4 ? 2 : 4);
  if (closed) {
    eyesClosed();
  } else {
    for (int x = 30; x <= 78; x += 48) {
      u8g2.drawRBox(x, 14, 20, 16, 4);
      u8g2.setDrawColor(0);
      u8g2.drawBox(x, 14, 20, 4);                      // the upper lid
      u8g2.drawDisc(x + 9 + look, 23, 3);
      u8g2.setDrawColor(1);
    }
  }
  u8g2.drawBox(30, 11, 20, 2);
  for (int t = 0; t < 3; t++) u8g2.drawLine(77, 9 + t, 99, 4 + t);
  if (talking) {
    mouthTalking();
    return;
  }
  for (int t = 0; t < 3; t++) {
    u8g2.drawLine(53, 43 + t, 68, 43 + t);
    u8g2.drawLine(68, 43 + t, 76, 40 + t);
    u8g2.drawLine(76, 40 + t, 80, 35 + t);
  }
}

static void drawCurious(bool closed) {
  if (closed) {
    eyesClosed();
  } else {
    u8g2.drawRBox(31, 11, 18, 18, 5);
    u8g2.drawRBox(76, 7, 24, 24, 7);
    u8g2.setDrawColor(0);
    u8g2.drawDisc(43, 17, 3);
    u8g2.drawDisc(91, 15, 4);
    u8g2.setDrawColor(1);
  }
  for (int t = 0; t < 2; t++) u8g2.drawLine(78, 3 + t, 100, 1 + t);
  if (talking) mouthTalking(); else u8g2.drawCircle(64, 41, 4);
}

static void drawThinking(bool closed) {
  if (closed) {
    eyesClosed();
  } else {
    for (int x = 30; x <= 78; x += 48) {
      u8g2.drawRBox(x, 8, 20, 22, 5);
      u8g2.setDrawColor(0);
      u8g2.drawDisc(x + 13, 14, 3);
      u8g2.setDrawColor(1);
    }
  }
  int n = (frame / 4) % 4;
  for (int i = 0; i < 3; i++) {
    if (i < n) u8g2.drawDisc(52 + i * 12, 42, 3);
    else u8g2.drawDisc(52 + i * 12, 42, 1);
  }
}

static void drawHeart(int x, int y, int r) {
  u8g2.drawDisc(x - r, y, r);
  u8g2.drawDisc(x + r, y, r);
  u8g2.drawTriangle(x - 2 * r, y + r / 2, x + 2 * r + 1, y + r / 2, x, y + 3 * r);
}

static void drawLove() {
  int r = (frame / 4) % 2 ? 5 : 6;                     // a slow heartbeat
  drawHeart(40, 15, r);
  drawHeart(88, 15, r);
  if (talking) mouthTalking(); else mouthSmile();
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

// ---------- Saathi: the same face, with glasses ----------

// Two round lenses around the eyes, the bridge between them and the arms to the sides.
static void glasses() {
  for (int x = 25; x <= 73; x += 48) {
    u8g2.drawRFrame(x, 4, 30, 30, 8);
    u8g2.drawRFrame(x + 1, 5, 28, 28, 7);
  }
  u8g2.drawBox(55, 13, 18, 2);
  u8g2.drawLine(25, 12, 15, 9);
  u8g2.drawLine(102, 12, 112, 9);
}

// Eyes that fit inside the lenses. dx, dy: where they look.
static void lensEyes(int h, int dx, int dy) {
  int y = 10 + (18 - h) / 2 + dy;
  u8g2.drawRBox(32 + dx, y, 16, h, 4);
  u8g2.drawRBox(80 + dx, y, 16, h, 4);
}

static void lensEyesClosed() {
  u8g2.drawBox(32, 18, 16, 3);
  u8g2.drawBox(80, 18, 16, 3);
}

static void saathiMouth() {
  u8g2.drawBox(57, 42, 14, 2);
  u8g2.drawLine(70, 41, 72, 40);       // a little lift at one end: never quite impressed
}

// An open book at the bottom; a page turns now and then.
static void drawBook() {
  u8g2.drawLine(44, 46, 64, 49);
  u8g2.drawLine(64, 49, 84, 46);
  u8g2.drawLine(44, 46, 44, 60);
  u8g2.drawLine(84, 46, 84, 60);
  u8g2.drawLine(44, 60, 64, 63);
  u8g2.drawLine(64, 63, 84, 60);
  u8g2.drawVLine(64, 49, 14);
  for (int i = 0; i < 3; i++) {        // lines of text on the pages
    u8g2.drawHLine(48, 51 + i * 3, 12);
    u8g2.drawHLine(68, 51 + i * 3, 12);
  }
  int t = frame % 40;                  // every 4 s, a page goes over in half a second
  if (t >= 35) {
    int x = 84 - (t - 35) * 5;
    u8g2.drawLine(64, 49, x, 44);
    u8g2.drawLine(x, 44, x, 58);
  }
}

static void drawSaathiRead() {
  glasses();
  bool book = text[0] == '\0';
  // the eyes run along a line, then jump back to the start of the next
  int dx = (frame % 16) / 2 - 4;
  lensEyes(8, dx, 6);
  if (talking) mouthTalking();
  else if (book) drawBook();
  else saathiMouth();
}

static void drawSaathiThink(bool closed) {
  glasses();
  if (closed) {
    lensEyesClosed();
  } else {
    lensEyes(16, 0, 0);
    u8g2.setDrawColor(0);
    u8g2.drawDisc(43, 13, 3);           // looking up and to the side
    u8g2.drawDisc(91, 13, 3);
    u8g2.setDrawColor(1);
  }
  if (talking) {
    mouthTalking();
    return;
  }
  int n = (frame / 4) % 4;
  for (int i = 0; i < 3; i++) u8g2.drawDisc(52 + i * 12, 45, i < n ? 3 : 1);
}

// A pencil writing a wobbly line under him.
static void drawSaathiWrite() {
  glasses();
  lensEyes(8, -3, 6);
  if (talking) {
    mouthTalking();
    return;
  }
  if (text[0] != '\0') {
    saathiMouth();
    return;
  }
  int len = (frame % 30) * 2;          // the line grows for 3 s, then starts again
  int px = 36, py = 56;
  for (int x = 0; x < len; x += 2) {
    int y = 56 + ((x / 2) % 4 < 2 ? -1 : 1);
    u8g2.drawLine(px, py, 36 + x, y);
    px = 36 + x;
    py = y;
  }
  // the pencil: a slanted body with its point on the line
  u8g2.drawLine(px, py, px + 4, py - 4);
  u8g2.drawLine(px + 1, py, px + 12, py - 11);
  u8g2.drawLine(px, py - 1, px + 11, py - 12);
  u8g2.drawLine(px + 12, py - 11, px + 11, py - 12);
}

static void drawSaathiSmug(bool closed) {
  glasses();
  if (closed) {
    lensEyesClosed();
  } else {
    for (int x = 32; x <= 80; x += 48) {
      u8g2.drawRBox(x, 13, 16, 12, 3);
      u8g2.setDrawColor(0);
      u8g2.drawBox(x, 13, 16, 4);        // the upper lid
      u8g2.drawDisc(x + 11, 20, 2);
      u8g2.setDrawColor(1);
    }
  }
  if ((frame % 30) < 4) {               // light catches the glasses
    u8g2.drawLine(96, 7, 99, 4);
    u8g2.drawLine(98, 9, 101, 6);
  }
  if (talking) {
    mouthTalking();
    return;
  }
  for (int t = 0; t < 2; t++) {
    u8g2.drawLine(55, 43 + t, 68, 43 + t);
    u8g2.drawLine(68, 43 + t, 74, 39 + t);
  }
}

static void drawSaathiShock(bool closed) {
  glasses();
  if (closed) lensEyesClosed(); else lensEyes(20, 0, -1);
  if (talking) mouthTalking(); else u8g2.drawCircle(64, 45, 6);
  u8g2.setFont(u8g2_font_7x13B_tf);
  u8g2.drawStr(116, 14, "!");
}

// The transformation, 1.8 s: rings spin out from the middle, a flash, then sparkles settle.
static void drawTransform() {
  int f = frame % 18;
  if (f < 8) {
    int r = 4 + f * 3;                  // at most 25, so the rings stay on the screen
    u8g2.drawCircle(64, 32, r);
    u8g2.drawCircle(64, 32, r / 2 + 1);
    for (int i = 0; i < 8; i++) {
      float a = i * PI / 4 + f * 0.35f;
      int x1 = 64 + (int)roundf((r + 3) * cosf(a)), y1 = 32 + (int)roundf((r + 3) * sinf(a));
      int x2 = 64 + (int)roundf((r + 9) * cosf(a)), y2 = 32 + (int)roundf((r + 9) * sinf(a));
      // U8g2's coordinates have no minus: a spoke off the screen would wrap round
      if (min(y1, y2) >= 0 && max(y1, y2) < 64) u8g2.drawLine(x1, y1, x2, y2);
    }
  } else if (f < 10) {
    u8g2.drawBox(0, 0, 128, 64);
  } else {
    static const uint8_t SPARK[][2] = {{20, 12}, {104, 10}, {40, 50}, {90, 52}, {64, 30}, {12, 40}, {116, 38}};
    int s = f < 14 ? f - 9 : 18 - f;    // grow, then shrink
    for (int i = 0; i < 7; i++) {
      int x = SPARK[i][0], y = SPARK[i][1], k = s + (i % 2);
      u8g2.drawHLine(x - k, y, 2 * k + 1);
      u8g2.drawVLine(x, y - k, 2 * k + 1);
    }
  }
}

// The ordinary mouth of a face, or the speaking one.
#define MOUTH(draw) do { if (talking) mouthTalking(); else { draw; } } while (0)

static void drawFace() {
  bool closed = blinking && canBlink(current);

  switch (current) {
    case FACE_HAPPY:
      if (closed) eyesClosed(); else eyesOpen(22);
      MOUTH(mouthSmile());
      break;

    case FACE_SAD:
      if (closed) eyesClosed(); else eyesOpen(18);
      MOUTH(mouthFrown());
      break;

    case FACE_SLEEPY:
      eyesClosed();
      MOUTH(mouthFlat(12));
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
      MOUTH(mouthWavy());
      u8g2.setFont(u8g2_font_7x13B_tf);
      u8g2.drawStr(112, 14, "?");
      break;

    case FACE_HOT:
      if (closed) eyesClosed(); else eyesOpen(14);
      MOUTH(u8g2.drawCircle(64, 41, 6));
      // sweat drop
      u8g2.drawTriangle(108, 22, 116, 22, 112, 12);
      u8g2.drawDisc(112, 24, 4);
      break;

    case FACE_NEUTRAL:
      if (closed) eyesClosed(); else eyesOpen(22);
      MOUTH(mouthFlat(24));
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

    case FACE_SMUG:
      drawSmug(closed);
      break;

    case FACE_CURIOUS:
      drawCurious(closed);
      break;

    case FACE_THINKING:
      drawThinking(closed);
      break;

    case FACE_LOVE:
      drawLove();
      break;

    case FACE_SAATHI:
      glasses();
      if (closed) lensEyesClosed(); else lensEyes(18, 0, 0);
      MOUTH(saathiMouth());
      break;

    case FACE_SAATHI_READ:
      drawSaathiRead();
      break;

    case FACE_SAATHI_THINK:
      drawSaathiThink(closed);
      break;

    case FACE_SAATHI_WRITE:
      drawSaathiWrite();
      break;

    case FACE_SAATHI_SMUG:
      drawSaathiSmug(closed);
      break;

    case FACE_SAATHI_SHOCK:
      drawSaathiShock(closed);
      break;

    case FACE_TRANSFORM:
      drawTransform();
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
    // the notes need the bottom, and the transformation the whole screen. The book and the
    // pencil are only drawn when there is no text.
    if (current != FACE_MUSIC && current != FACE_TRANSFORM) drawText();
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
  scheduleGlance(millis());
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
    frame = 0;
    nextFrame = millis() + ANIM_FRAME_MS;
    gaze = 0;
    scheduleGlance(millis());
    dirty = true;
  }
}

void facesTalk(unsigned long ms) {
  bool was = talking;
  talking = ms > 0;
  talkEnd = millis() + min(ms, (unsigned long)TALK_MAX_MS);
  if (talking != was) {
    if (!animated(current)) frame = 0;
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

  if (talking && (long)(now - talkEnd) >= 0) {
    talking = false;
    dirty = true;
  }

  // now and then a look to the side, so he doesn't stare
  if (!booting && canGlance(current) && !talking && (long)(now - nextGlance) >= 0) {
    if (gaze == 0) {
      gaze = random(2) ? 6 : -6;
      nextGlance = now + GLANCE_MS;
    } else {
      gaze = 0;
      scheduleGlance(now);
    }
    dirty = true;
  }

  if (!booting && (animated(current) || talking) && (long)(now - nextFrame) >= 0) {
    frame++;
    nextFrame = now + ANIM_FRAME_MS;
    dirty = true;
  }

  if (dirty) render();
}

void facesDrawNow() {
  render();
}
