#pragma once
#include <algorithm>
#include <cstdint>

// Fonts as studio/fonts.py cuts them. Widths count in sixteenths of a pixel.
struct Letter {
  uint16_t code, wide;
  uint8_t w, h;
  int8_t x, y; // Left edge, and the top above the base line.
  uint32_t at; // Two pixels in every byte, and every row starts with a new one.
};
struct Font {
  uint8_t high, base; // Height of a line, and the base line below its top.
  uint16_t count, pairCount;
  const Letter *letters;
  const uint8_t *bits;
  const uint32_t *pairs; // Left letter << 16 | right letter, in order.
  const int8_t *shifts;

  // Letters that are missing count as a question mark.
  const Letter &find(uint32_t code) const {
    if (code >= 32 && code < 127)
      return letters[code - 32];
    const Letter *end = letters + count;
    const Letter *at = std::lower_bound(letters, end, code, [](const Letter &l, uint32_t c) { return l.code < c; });
    return at < end && at->code == code ? *at : letters['?' - 32];
  }
  int kern(uint32_t left, uint32_t right) const {
    const uint32_t key = left << 16 | right, *end = pairs + pairCount, *at = std::lower_bound(pairs, end, key);
    return at < end && *at == key ? shifts[at - pairs] : 0;
  }
};
