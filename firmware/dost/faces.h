// Faces on the OLED with U8g2: eyes, mouth, extras, blinking and one text line.
#pragma once
#include <Arduino.h>

enum Face {
  FACE_HAPPY,
  FACE_SAD,
  FACE_SLEEPY,
  FACE_CONFUSED,
  FACE_HOT,
  FACE_NEUTRAL,
  FACE_LISTENING,
  FACE_OFFLINE
};

void facesBegin();
void facesShowBoot();                 // "DOST" splash
void facesSetFace(Face face);
Face facesGetFace();
void facesSetText(const char *text);  // one line at the bottom ("" clears)
void facesUpdate(unsigned long now);  // blinking and redraws
void facesDrawNow();                  // redraw straight away

// Turns a name like "happy" into a Face. Returns false if unknown.
bool faceFromName(const char *name, Face *out);
