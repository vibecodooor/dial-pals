#pragma once
#include "brush.h"
#include "layout.h"

// Writing on a transparent sheet. The letters are set once. After that the whole sheet can be laid
// over a picture in every frame, at any strength and a few pixels further up or down.
struct Ink {
  static constexpr int width = 330, height = 180;
  static constexpr size_t bytes = width * height;
  uint8_t *mask = nullptr;
  int16_t first[height], last[height];
  int left = 0, top = 0, deep = 0; // Where the sheet lies on the screen, and how many rows it needs.

  void clear(int x, int y, int rows) {
    left = x, top = y, deep = std::min(rows, height);
    std::memset(mask, 0, deep * width);
    std::fill(first, first + height, width);
    std::fill(last, last + height, -1);
  }
  // Goes through the letters of a line and tells where each one starts, in sixteenths of a pixel.
  template <class Each> static int walk(const Font &font, const char *text, int size, Each each) {
    int x = 0;
    uint32_t before = 0;
    for (uint32_t at = 0; int(at) < size;) {
      const uint32_t code = Layout::next(text, at);
      const Letter &letter = font.find(code);
      x += before ? font.kern(before, code) : 0;
      each(letter, x);
      x += letter.wide;
      before = code;
    }
    return x;
  }
  static int measure(const Font &font, const char *text, int size) {
    return (walk(font, text, size, [](const Letter &, int) {}) + 15) / 16;
  }
  // One line in the middle of the screen. Returns its width.
  int line(const Font &font, const char *text, int size, int y) {
    const int wide = measure(font, text, size), base = y - top + font.base;
    const int start = (180 - left) * 16 - wide * 8;
    walk(font, text, size, [&](const Letter &letter, int x) {
      const int x0 = ((start + x + 8) >> 4) + letter.x;
      const uint8_t *bits = font.bits + letter.at;
      for (int j = 0; j < letter.h; ++j, bits += (letter.w + 1) / 2) {
        const int row = base - letter.y + j;
        if (row < 0 || row >= deep)
          continue;
        for (int i = std::max(0, -x0); i < std::min<int>(letter.w, width - x0); ++i) {
          const uint8_t dark = (i & 1 ? bits[i / 2] & 15 : bits[i / 2] >> 4) * 17;
          mask[row * width + x0 + i] = std::max(mask[row * width + x0 + i], dark);
        }
        first[row] = std::min<int>(first[row], std::max(0, x0));
        last[row] = std::max<int>(last[row], std::min(width, x0 + letter.w) - 1);
      }
    });
    return wide;
  }
  // A short line on a sheet of its own. It ends with dots when there is no room for all of it.
  int label(const char *text, int y, int room) {
    char part[260];
    int size = std::min(int(strlen(text)), 250);
    while (size && (text[size] & 0xc0) == 0x80)
      --size;
    const auto trim = [&] {
      do
        --size;
      while (size > 0 && (part[size] & 0xc0) == 0x80);
    };
    clear(180 - width / 2, y, 24);
    std::memcpy(part, text, size);
    part[size] = 0;
    if (measure(inter16, part, size) > room) {
      while (size > 0 && measure(inter16, part, size) > room - 14)
        trim();
      std::memcpy(part + size, "…", 4);
      size += 3;
    }
    return line(inter16, part, size, y);
  }
  HOT void lay(uint16_t *to, int dx, int dy, uint16_t color, float strength, int from, int end) const {
    const int alpha = strength >= 1 ? 257 : int(strength * 256);
    const uint32_t front = Brush::spread(color);
    for (int j = from; j < end; ++j) {
      const int y = top + dy + j, shift = left + dx;
      if (y < 0 || y >= Brush::W || alpha <= 0)
        continue;
      const uint8_t *in = mask + j * width;
      uint16_t *out = to + y * Brush::W + shift;
      for (int i = std::max<int>(first[j], -shift), last_ = std::min<int>(last[j], Brush::W - 1 - shift); i <= last_; ++i) {
        const uint32_t part = (in[i] * alpha + 1024) >> 11;
        if (!part)
          continue;
        if (part == 32) {
          out[i] = color;
          continue;
        }
        const uint32_t c = Brush::blend(Brush::spread(out[i]), front, part);
        out[i] = c | c >> 16;
      }
    }
  }
};
