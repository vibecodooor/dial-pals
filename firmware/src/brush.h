#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include "cores.h"

// One number for everything that decides how a thing looks. The shift matters: without it two small
// steps to the left, such as -2 and -2, can cancel out and look like no step at all.
struct Look {
  uint32_t sum = 2166136261u;
  void add(uint32_t value) {
    sum = (sum ^ value) * 16777619u;
    sum ^= sum >> 15;
  }
};

// Painting with soft edges into a 360 x 360 picture of 16-bit colour.
struct Brush {
  static constexpr int W = 360;
  static constexpr float lightX = -.55f, lightY = -.835f; // Everything shiny is lit from up here.

  static constexpr uint16_t rgb(int c) { return ((c >> 8) & 0xf800) | ((c >> 5) & 0x7e0) | ((c >> 3) & 31); }
  static uint32_t spread(uint32_t c) { return (c | c << 16) & 0x07e0f81f; }
  static uint32_t blend(uint32_t a, uint32_t b, uint32_t part) {
    return ((a * (32 - part) + b * part + 0x02008010) >> 5) & 0x07e0f81f;
  }
  static uint16_t over(uint16_t front, uint16_t back, float alpha) {
    const int part = alpha <= 0 ? 0 : alpha >= 1 ? 32 : int(alpha * 32 + .5f);
    const uint32_t c = blend(spread(back), spread(front), part);
    return c | c >> 16;
  }

  // Shapes are given as signed distances.

  template <class Distance>
  static void shape(uint16_t *to, float x, float y, float rx, float ry, uint16_t color, float alpha, Distance distance) {
    const int x0 = std::max(0, int(x - rx)), x1 = std::min(W - 1, int(x + rx) + 1);
    const int y0 = std::max(0, int(y - ry)), y1 = std::min(W - 1, int(y + ry) + 1);
    for (int j = y0; j <= y1; ++j)
      for (int i = x0; i <= x1; ++i) {
        const float cover = .5f - distance(i - x, j - y);
        if (cover > 0)
          to[j * W + i] = over(color, to[j * W + i], alpha * std::min(1.f, cover));
      }
  }
  static float rod(float x, float y, float ax, float ay, float bx, float by, float r) {
    const float dx = bx - ax, dy = by - ay, px = x - ax, py = y - ay;
    const float t = std::clamp((px * dx + py * dy) / (dx * dx + dy * dy + .0001f), 0.f, 1.f);
    return std::sqrt((px - t * dx) * (px - t * dx) + (py - t * dy) * (py - t * dy)) - r;
  }
  static void line(uint16_t *to, float ax, float ay, float bx, float by, float r, uint16_t color, float alpha) {
    const float x = (ax + bx) / 2, y = (ay + by) / 2;
    shape(to, x, y, std::abs(ax - bx) / 2 + r + 1, std::abs(ay - by) / 2 + r + 1, color, alpha,
          [&](float i, float j) { return rod(i + x, j + y, ax, ay, bx, by, r); });
  }
  static void disc(uint16_t *to, float x, float y, float r, uint16_t color, float alpha = 1) {
    shape(to, x, y, r + 1, r + 1, color, alpha, [&](float i, float j) { return std::sqrt(i * i + j * j) - r; });
  }
  // An upright pill, for the bars of a sound wave.
  static void bar(uint16_t *to, float x, float y, float half, float r, uint16_t color, float alpha) {
    const float core = std::max(0.f, half - r);
    for (int j = int(y - half); j <= int(y + half) + 1; ++j) {
      const float dy = std::max(0.f, std::abs(j - y) - core);
      if (dy >= r + .5f)
        continue;
      const float wide = std::sqrt((r + .5f) * (r + .5f) - dy * dy);
      for (int i = std::max(0, int(x - wide)); i <= std::min(W - 1, int(x + wide) + 1); ++i)
        if (const float cover = wide - std::abs(i - x); cover > 0)
          to[j * W + i] = over(color, to[j * W + i], alpha * std::min(1.f, cover));
    }
  }
  // Short arcs on both sides of a centre.
  static void waves(uint16_t *to, float x, float y, float r, int high, uint16_t color, float alpha) {
    for (int j = -high; j <= high; ++j) {
      const float at = std::sqrt(r * r - j * j), fade = std::min(1.f, (high + 1 - std::abs(j)) * .5f);
      for (int side : {-1, 1})
        for (int i = std::max(0, int(x + side * at) - 2); i <= std::min(W - 1, int(x + side * at) + 3); ++i)
          if (const float cover = 1.6f - std::abs(i - x - side * at); cover > 0)
            to[(int(y) + j) * W + i] = over(color, to[(int(y) + j) * W + i], alpha * fade * std::min(1.f, cover));
    }
  }
  // A raised drop of glass. Its body takes the colour and its edge catches the light.
  static void drop(uint16_t *to, float x, float y, float halfWidth, float r, uint16_t color, float body, float alpha = 1) {
    const float core = std::max(0.f, halfWidth - r);
    const int x0 = std::max(0, int(x - halfWidth - 1)), x1 = std::min(W - 1, int(x + halfWidth) + 2);
    const int y0 = std::max(0, int(y - r - 1)), y1 = std::min(W - 1, int(y + r) + 2);
    for (int j = y0; j <= y1; ++j) {
      const float dy = j - y, tone = body * (1.08f - .16f * (dy / r + 1) / 2);
      const float inside = (r - 3) * (r - 3) - dy * dy, half = inside > 0 ? core + std::sqrt(inside) : 0;
      const int in0 = std::max(0, int(std::ceil(x - half))), in1 = half > 0 ? std::min(W - 1, int(x + half)) : in0 - 1;
      const uint32_t part = std::clamp(int(tone * alpha * 32 + .5f), 0, 32), tint = spread(color) * part + 0x02008010;
      for (int i = in0; i <= in1; ++i) {
        const uint32_t c = (spread(to[j * W + i]) * (32 - part) + tint) >> 5 & 0x07e0f81f;
        to[j * W + i] = c | c >> 16;
      }
      for (int i = x0; i <= x1; ++i) {
        if (i == in0 && in1 >= in0) {
          i = in1;
          continue;
        }
        const float dx = i - x - std::clamp(i - x, -core, core), flat = dx * dx + dy * dy;
        uint16_t &p = to[j * W + i];
        const float d = std::sqrt(flat) + .001f, cover = std::clamp(r + .5f - d, 0.f, 1.f);
        if (cover <= 0)
          continue;
        const float lit = (dx * lightX + dy * lightY) / d, hi = lit > 0 ? lit * lit : .55f * lit * lit;
        const float edge = std::max(0.f, 1 - std::abs(r - .6f - d) * .7f);
        p = over(color, p, tone * cover * alpha);
        p = over(0xffff, p, edge * cover * (.14f + .66f * hi) * alpha);
      }
    }
  }
};
