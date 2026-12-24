#pragma once
#include <cstdint>

// The angle of something that swings with the clock. A float cannot tell one millisecond from the next
// after a few hours, so the full turns are taken away while the number is still whole.
inline float swing(uint32_t ms, float speed) {
  constexpr float radian = 683565275.6f; // Of a turn with 2^32 steps.
  return int32_t(ms * uint32_t(speed * radian)) / radian;
}
