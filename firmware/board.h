#pragma once
#include <cstdint>

namespace dial {
struct Input {
  uint32_t ms; // Time since boot. Use unsigned differences for timers.
  int x, y;    // Screen pixels, valid while down is true.
  bool down;
  int32_t clicks; // Signed change since the previous sample, clockwise positive.
};
void buzz();
void purr();
void setBrightness(int percent); // 5 to 100.
void push(const uint16_t *picture, int left, int top, int right, int bottom);
} // namespace dial

namespace app {
void begin();
void step(const dial::Input &input);
bool due(uint32_t ms); // The next picture should begin now.
} // namespace app
