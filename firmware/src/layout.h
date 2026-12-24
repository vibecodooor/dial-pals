#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "fonts.h"

// Text set into a round window. Every line is as wide as the circle allows at its height. Short
// text gets large letters. Text that fills more than one window is divided into leaves.
struct Layout {
  static constexpr int most = 7, leaves = 24, reach = 160;
  struct Line {
    int from = 0, size = 0, y = 0; // Bytes of the text, and the top of the line.
  };
  struct Type {
    const Font *font;
    int pitch, lines;
  };
  static constexpr Type types[] = {{&inter30, 38, 4}, {&inter24, 31, 5}, {&inter19, 24, 7}};

  int top = 96, bottom = 265;
  const Type *type = types;
  int start[leaves + 1] = {};
  int count = 0; // Leaves.
  Line line[most];
  int used = 0;

  // One letter of UTF-8. Broken bytes count as letters of their own.
  static uint32_t next(const char *text, uint32_t &at) {
    const uint8_t c = text[at++];
    const int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
    uint32_t letter = more == 3 ? c & 7 : more == 2 ? c & 15 : more ? c & 31 : c;
    for (int i = 0; i < more && (text[at] & 0xc0) == 0x80; ++i)
      letter = letter << 6 | (text[at++] & 0x3f);
    return letter;
  }
  static float room(int y, int height) {
    const float far = std::max(std::abs(y - 180), std::abs(y + height - 180));
    return far < reach ? 2 * std::sqrt(float(reach * reach) - far * far) : 0;
  }
  // Fills one line and returns where the next one starts.
  static int fill(const char *text, int from, const Font &font, float width, Line &out) {
    while (text[from] == ' ')
      ++from;
    uint32_t at = from;
    int end = from, resume = from;
    float x = 0;
    while (text[at]) {
      const uint32_t before = at, letter = next(text, at);
      if (letter == ' ')
        end = before, resume = at;
      x += font.find(letter).wide / 16.f;
      if (x > width && letter != ' ') {
        if (end == from) // One long word. It has to break somewhere.
          end = resume = std::max<int>(before, from + 1);
        out.from = from, out.size = end - from;
        return resume;
      }
      if (letter == '-' || letter == '/')
        end = resume = at;
    }
    out.from = from, out.size = at - from;
    return at;
  }
  // Tries to set the text from here on in this many lines, centred in the window.
  int place(const char *text, int from, const Type &t, int lines) {
    int y = (top + bottom - lines * t.pitch) / 2;
    for (used = 0; used < lines && text[from]; ++used, y += t.pitch) {
      line[used].y = y;
      from = fill(text, from, *t.font, room(y, t.pitch), line[used]);
    }
    return from;
  }
  void set(const char *text) {
    const int length = strlen(text);
    count = 1;
    start[0] = 0;
    for (const Type &t : types)
      for (int lines = 1; lines <= t.lines; ++lines)
        if (place(text, 0, t, lines) >= length) {
          type = &t;
          return;
        }
    type = &types[2];
    for (int from = 0; count <= leaves; ++count) {
      from = place(text, from, *type, type->lines);
      start[count] = from;
      if (from >= length)
        return;
    }
    count = leaves;
  }
  void open(const char *text, int leaf) {
    leaf = std::clamp(leaf, 0, count - 1);
    const int length = strlen(text);
    if (leaf < count - 1) {
      place(text, start[leaf], *type, type->lines);
      return;
    }
    for (int lines = 1; lines <= type->lines; ++lines)
      if (place(text, start[leaf], *type, lines) >= length)
        return;
  }
};
