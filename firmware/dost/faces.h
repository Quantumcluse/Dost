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
  FACE_OFFLINE,
  FACE_ANGRY,
  FACE_MUSIC,     // a song is playing: rolling eyes and sound waves
  FACE_JOKE,      // no face: the joke fills the screen
  FACE_LAUGH      // laughing, with the punchline below
};

void facesBegin();
void facesShowBoot();                 // "DOST" splash
void facesSetFace(Face face);
Face facesGetFace();
void facesSetText(const char *text);  // line under the face, or the whole joke ("" clears)
void facesUpdate(unsigned long now);  // blinking and redraws
void facesDrawNow();                  // redraw straight away

// Turns a name like "happy" into a Face. Returns false if unknown.
bool faceFromName(const char *name, Face *out);
