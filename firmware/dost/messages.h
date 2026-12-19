// Line-delimited JSON over USB. Reads commands from the laptop, sends readings,
// touches, sound clips, boot and ack messages. Also runs the offline behaviour.
#pragma once
#include <Arduino.h>

void messagesBegin();
void messagesUpdate(unsigned long now);

void messagesSendBoot();
void messagesSendTouch();
void messagesSendAck(long id);
void messagesSendReading(float temp, float hum, int light, bool ok);
void messagesSendAudioHeader(uint32_t rate, uint32_t bytes);
void messagesSendStreamHeader(uint32_t rate);   // before a recording sent in pieces
