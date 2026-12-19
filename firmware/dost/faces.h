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
  FACE_MUSIC,     // a song is playing: headphones, swaying head, notes
  FACE_JOKE,      // a winking face with the joke below (a very long joke fills the screen)
  FACE_LAUGH,     // laughing, with the punchline below
  FACE_SMUG,      // pleased with himself: half-closed eyes looking sideways
  FACE_CURIOUS,   // one big eye, raised eyebrow, looking up
  FACE_THINKING,  // looking up, dots counting
  FACE_LOVE,      // hearts for eyes
  // Saathi, the study personality: everything with glasses on
  FACE_SAATHI,        // calm, studious
  FACE_SAATHI_READ,   // eyes moving along the lines of an open book, a page turns now and then
  FACE_SAATHI_THINK,  // looking up over the glasses, dots counting
  FACE_SAATHI_WRITE,  // looking down at a pencil that writes
  FACE_SAATHI_SMUG,   // half-closed eyes, a smirk and a glint on the glasses
  FACE_SAATHI_SHOCK,  // wide eyes, an open mouth and "!"
  FACE_TRANSFORM      // the transformation: rings, a flash and sparkles
};

void facesBegin();
void facesShowBoot();                 // "DOST" splash
void facesSetFace(Face face);
Face facesGetFace();
void facesSetText(const char *text);  // line under the face, or the whole joke ("" clears)
void facesTalk(unsigned long ms);     // moves the mouth for this long (0 stops)
void facesUpdate(unsigned long now);  // blinking, small movements and redraws
void facesDrawNow();                  // redraw straight away

// Turns a name like "happy" into a Face. Returns false if unknown.
bool faceFromName(const char *name, Face *out);
